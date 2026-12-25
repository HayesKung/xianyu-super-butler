#!/usr/bin/env python3
"""期1 自动闭环决策与护栏引擎（仅本机回环调用）。

职责：白名单意图判定、价格底线硬编码校验、禁语与合规过滤、决策链复用管家台账、
单发送者锁/接管暂停、消息指纹幂等、轮次限额、夜间限制、总开关与风控停发。

红线：
- 不接触 Cookie/Token/密码，不发起任何网络请求；
- 不把买家隐私原文、链接提取码、卡密内容写入日志或事件台账；
- 非白名单、破底线、议价、退款/投诉/改价/定制报价一律生成草稿并转人工，不自动发送。
"""

import hashlib
import re
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from db_manager import db_manager
from loguru import logger

PRICE_FLOOR = {
    '作图报价': 29.9,
    '作图底线': 19.9,
    '小改起': 29.9,
    '新做模板起': 59.9,
    '复杂闭环起': 99.9,
    '数字产品': '标价即底线，不议价',
}

# 白名单 5 类意图
WHITELIST_INTENTS = ('delivery', 'file_help', 'price', 'catalog', 'stock')
INTENT_NAMES = {
    'delivery': '发货方式/多久发货',
    'file_help': '文件格式/怎么打开/打不开怎么办',
    'price': '价格询问（复述标价即底线）',
    'catalog': '样板/目录询问（仅文字版结构说明）',
    'stock': '是否在售/库存（以管家台账为准）',
}

# 一律转人工的关键词（先于白名单判定）
ESCALATE_PATTERNS = (
    ('退款', r'退款|退钱|退货|退单|返款|申请退'),
    ('投诉', r'投诉|差评|举报|纠纷|差评威胁|曝光|消协|平台介入'),
    ('改价议价', r'改价|便宜|优惠|折扣|少点|便宜点|最低价|底价|砍价|议价|还价|讲价|能少|让点'),
    ('定制报价', r'定制|约稿|头像|壁纸|拼豆|插画|宠物|设计|做图|出图|报价|改图|小改|新做'),
    ('售后争议', r'描述不符|没收到|未收到|少了|发错|不对|不能用|链接失效|失效|补发|发票'),
    ('人工诉求', r'转人工|人工|客服|找老板|负责人|打电话|联系我'),
    ('导流风险', r'微信|\bvx\b|\bWX\b|加V|QQ|邮箱|站外|私聊|电话|支付宝转账'),
    ('承诺风险', r'收益|赚钱|稳赚|回报|终身更新|包更新|保值|投资|一定赚'),
    ('风控/验证', r'滑块|验证|风控|限制|异常|警告|冻结|封号'),
)

# 回复禁语（不导流、不加微信、不发站外链接、不出现国外AI产品名、不承诺收益/终身更新）
FORBIDDEN_REPLY = re.compile(
    r'微信|\bvx\b|\bweixin\b|\bQQ\b|邮箱|加V|私聊|'
    r'https?://|www\.|pan\.baidu|提取码|网盘链接|'
    r'ChatGPT|\bGPT\b|\bOpenAI\b|Claude|Midjourney|Stable\s*Diffusion|ComfyUI|\bGrok\b|Gemini|\bSora\b|Runway|'
    r'收益|赚钱|稳赚|终身更新|包更新|永久更新|保证|绝对|包赚|投资回报',
    re.I,
)

AMOUNT_RE = re.compile(r'(?:[¥￥]\s*(\d+(?:\.\d+)?))|(?:(\d+(?:\.\d+)?)\s*(?:元|块|rmb))', re.I)
DISCOUNT_RE = re.compile(r'打折|优惠|减\d|立减|最低|可以少|议价|还价|砍价|改价|底价|折扣|便宜点')

WHITELIST_RULES = {
    'delivery': {
        'patterns': r'多久发货|什么时候发|怎么发货|发货方式|发货吗|自动发货|怎么领|怎么拿|发什么|拍下.*发|付款.*发|发链接|卡密',
        'template': '您好，本店数字商品拍下付款后自动发货，链接或卡密会直接发到闲鱼聊天里，一般几分钟内到账；如未收到请留言，我会人工核对补发。',
    },
    'file_help': {
        'patterns': r'什么格式|文件格式|怎么打开|打不开|打开方式|用啥打开|用什么打开|pdf|excel|xlsx|打印|看不了|打不了',
        'template': '您好，电子资料按商品标注格式提供（PDF/Excel 等），用手机或电脑自带的 PDF/表格软件即可打开；若遇到打不开，请截图留言，售后包打不开与描述不符的处理。',
    },
    'price': {
        'patterns': r'多少钱|什么价|几块钱|价格|标价|售价|多少钱一个|怎么卖|咋卖|便宜吗|贵吗',
        'template': '',  # 由台账商品标价动态生成，不硬编码
    },
    'catalog': {
        'patterns': r'样板|样品|目录|包含什么|包含哪些|有什么内容|结构|清单|样例|发个图|发张图|看看内容|预览',
        'template': '',  # 只发文字版结构说明，来自台账 item_description，不发无水印原图
    },
    'stock': {
        'patterns': r'在售吗|还有吗|有货吗|库存|有卖吗|下架了吗|还能拍吗|有没有',
        'template': '您好，商品在售，拍下页面显示可拍即有货，付款后自动发货。',
    },
}


def redact(text: Any, limit: int = 160) -> str:
    """日志与事件脱敏：去 URL/提取码/卡密/长数字/邮箱，避免落买家隐私原文。"""
    s = str(text or '')
    s = re.sub(r'https?://\S+|www\.\S+', '[链接已脱敏]', s, flags=re.I)
    s = re.sub(r'(提取码|密码|卡密|激活码|兑换码|口令)\s*[:：=]?\s*\S+', r'\1=[已脱敏]', s, flags=re.I)
    s = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[邮箱已脱敏]', s)
    s = re.sub(r'\b\d{6,}\b', '[数字已脱敏]', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s[:limit]


def fingerprint(conversation: str, buyer_text: str) -> str:
    norm = re.sub(r'\s+', '', str(buyer_text or ''))
    raw = f'{conversation or ""}|{norm}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]


def classify_intent(text: str) -> Tuple[Optional[str], str]:
    """先判转人工风险，再判白名单意图。返回 (intent, escalate_reason)。"""
    s = str(text or '')
    for reason, pat in ESCALATE_PATTERNS:
        if re.search(pat, s, re.I):
            return None, reason
    for intent, cfg in WHITELIST_RULES.items():
        if re.search(cfg['patterns'], s, re.I):
            return intent, ''
    return None, '未命中白名单'


def _active_cookie_ids():
    return list((db_manager.get_all_cookies(1) or {}).keys())


def ledger_allowed_amounts():
    """本机默认用户在售台账的全部标价；数字产品「标价即底线」的唯一合法金额集合。"""
    ids = _active_cookie_ids()
    try:
        cur = db_manager.conn.cursor()
        if ids:
            ph = ','.join('?' for _ in ids)
            cur.execute(f'SELECT item_price FROM item_info WHERE cookie_id IN ({ph})', tuple(ids))
        else:
            cur.execute('SELECT item_price FROM item_info')
        amounts = []
        for (p,) in cur.fetchall():
            m = AMOUNT_RE.search(str(p or ''))
            if m:
                amounts.append(float(m.group(1) or m.group(2)))
        return amounts
    except Exception as e:
        logger.warning(f'[auto_loop] 读取台账价格失败: {e}')
        return []


def _ledger_price(item_title: str = '') -> Optional[float]:
    """从管家台账读取标价；不做任何硬编码商品清单。"""
    try:
        cur = db_manager.conn.cursor()
        ids = _active_cookie_ids()
        where = 'WHERE cookie_id IN (' + ','.join('?' for _ in ids) + ')' if ids else ''
        args = tuple(ids)
        if item_title:
            cur.execute(f'SELECT item_title, item_price FROM item_info {where} AND item_title LIKE ? LIMIT 1' if where else
                        'SELECT item_title, item_price FROM item_info WHERE item_title LIKE ? LIMIT 1',
                        args + (f'%{item_title[:16]}%',))
        else:
            cur.execute('SELECT item_title, item_price FROM item_info ' + where, args)
        prices = []
        for title, price in cur.fetchall():
            m = AMOUNT_RE.search(str(price or ''))
            if m:
                prices.append(float(m.group(1) or m.group(2)))
        return min(prices) if prices else None
    except Exception as e:
        logger.warning(f'[auto_loop] 读取台账价格失败: {e}')
        return None


def ledger_item_count(expected_on_sale: Optional[int] = None) -> Tuple[bool, int]:
    """按本机默认用户口径统计台账商品件数；与 /browser-mode/rules 保持一致。"""
    try:
        cookie_ids = list((db_manager.get_all_cookies(1) or {}).keys())
        cur = db_manager.conn.cursor()
        if cookie_ids:
            placeholders = ','.join('?' for _ in cookie_ids)
            cur.execute(f'SELECT COUNT(*) FROM item_info WHERE cookie_id IN ({placeholders})', tuple(cookie_ids))
        else:
            cur.execute('SELECT COUNT(*) FROM item_info')
        ledger = int(cur.fetchone()[0] or 0)
        if expected_on_sale is None or int(expected_on_sale) <= 0:
            return False, ledger
        return ledger == int(expected_on_sale), ledger
    except Exception:
        return False, 0


def _ledger_consistent(expected_on_sale: Optional[int]) -> Tuple[bool, int]:
    """台账与在售口径一致性：未配置口径时 fail-closed，停自动答价。"""
    return ledger_item_count(expected_on_sale)


def evaluate_reply(reply: str, intent: str, is_custom: bool = False, allowed_amounts=None) -> Tuple[bool, str]:
    """回复护栏：禁语、价格底线、折扣措辞、长度。

    数字产品「标价即底线」以管家台账标价为唯一合法金额；其余金额低于作图底线 ¥19.9 一律拦截。
    """
    text = str(reply or '').strip()
    if not text or len(text) > 400:
        return False, '回复为空或超长'
    if FORBIDDEN_REPLY.search(text):
        return False, '回复命中禁语/导流/国外AI产品名/收益承诺'
    if DISCOUNT_RE.search(text):
        return False, '回复含议价/改价/折扣措辞'
    allowed = {round(float(x), 2) for x in (allowed_amounts or [])}
    for m in AMOUNT_RE.finditer(text):
        amt = float(m.group(1) or m.group(2))
        if intent == 'price' and not is_custom and round(amt, 2) in allowed:
            continue  # 台账标价即底线，允许原样复述
        if amt < PRICE_FLOOR['作图底线']:
            return False, f'回复含低于底线金额 {amt}'
        if intent != 'price' and is_custom:
            return False, '非价格询问的台账规则含金额，转人工核对'
    return True, ''


def _decision_chain(buyer_text: str, intent: str, item_id: str, item_title: str) -> Tuple[str, str]:
    """复用管家决策链：商品指定规则 > 关键词 > 默认 > 白名单模板。AI 仅润色模板且默认关闭。"""
    allowed_amounts = ledger_allowed_amounts()
    try:
        cur = db_manager.conn.cursor()
        # 1) 商品专属回复
        if item_id:
            cur.execute('SELECT reply_content FROM item_replay WHERE item_id = ? LIMIT 1', (str(item_id),))
            row = cur.fetchone()
            if row and row[0]:
                ok, _ = evaluate_reply(row[0], intent, is_custom=True)
                if ok:
                    return str(row[0]).strip(), 'item_replay'
        # 2) 关键词规则
        cur.execute('SELECT keyword, reply FROM keywords')
        for kw, reply in cur.fetchall():
            if kw and str(kw).strip() in str(buyer_text or '') and reply:
                ok, _ = evaluate_reply(reply, intent, is_custom=True)
                if ok:
                    return str(reply).strip(), 'keyword'
        # 3) 默认回复（仅在发货/在售类允许）
        if intent in ('delivery', 'stock'):
            cur.execute('SELECT enabled, reply_content FROM default_replies LIMIT 1')
            row = cur.fetchone()
            if row and row[0] and row[1]:
                ok, _ = evaluate_reply(row[1], intent, is_custom=True)
                if ok:
                    return str(row[1]).strip(), 'default_reply'
    except Exception as e:
        logger.warning(f'[auto_loop] 读取管家规则失败: {e}')
    # 4) 白名单确定性模板（AI 润色默认关闭，不自由发挥承诺）
    cfg = WHITELIST_RULES.get(intent, {})
    base = cfg.get('template', '')
    if intent == 'price':
        price = _ledger_price(item_title)
        if price is None:
            return '', 'no_ledger_price'
        if is_custom_item(item_title):
            base = f'您好，该项为定制类，起价按档位 ¥29.9 / ¥59.9 / ¥99.9，具体报价需人工核对后给您确认。'
        else:
            base = f'您好，标价 ¥{price:g}，数字商品标价即底线，拍下后自动发货。'
    elif intent == 'catalog':
        desc = ''
        try:
            cur = db_manager.conn.cursor()
            if item_id:
                cur.execute('SELECT item_description FROM item_info WHERE item_id = ? LIMIT 1', (str(item_id),))
            else:
                cur.execute('SELECT item_description FROM item_info WHERE item_title LIKE ? LIMIT 1', (f'%{item_title[:16]}%',))
            row = cur.fetchone()
            desc = str(row[0] or '') if row else ''
        except Exception:
            pass
        desc = re.sub(r'\s+', ' ', desc).strip()[:110]
        base = f'您好，内容结构以商品页文字说明为准：{desc}' if desc else '您好，目录与结构说明请看商品页文字介绍，拍照/原图不自动发送，拍下后按规则自动发货。'
    ok, reason = evaluate_reply(base, intent, allowed_amounts=allowed_amounts)
    return (base, 'whitelist_template') if ok else ('', reason)


def is_custom_item(title: str) -> bool:
    return bool(re.search(r'作图|定制|头像|壁纸|拼豆|插画|宠物|设计|约稿', str(title or ''), re.I))


def decide(payload: Dict[str, Any]) -> Dict[str, Any]:
    """给出单条买家消息的处理决定；不发任何消息、不接触凭据。"""
    conversation = str(payload.get('conversation') or payload.get('buyer') or '未知会话')[:80]
    buyer_text = str(payload.get('buyer_text') or '')[:1000]
    item_id = str(payload.get('item_id') or '')
    item_title = str(payload.get('item_title') or '')[:120]
    fp = str(payload.get('fingerprint') or fingerprint(conversation, buyer_text))
    now = datetime.now()
    now_str = now.strftime('%Y-%m-%d %H:%M:%S')
    round_key = now.strftime('%Y-%m-%d %H:%M')[:15]  # 5 分钟一轮

    def result(action: str, intent: str, reason: str, reply: str = '', rule: str = '') -> Dict[str, Any]:
        # 草稿转人工也记指纹，避免下一轮对同一条消息重复告警；发送结果由 record_result 最终确认
        if action == 'draft':
            db_manager.add_auto_loop_fingerprint(fp, redact(conversation, 60), intent, 'draft')
        return {
            'action': action, 'intent': intent, 'reason': reason,
            'reply': reply, 'rule': rule, 'conversation': conversation,
            'fingerprint': fp, 'at': now_str, 'round_key': round_key,
        }

    state = db_manager.get_auto_loop_state()
    # 0) 风控停发（滑块/警告/限流）：立即停，不重试绕过
    if int(state.get('risk_halt') or 0):
        return result('skip', '', 'risk_halt: 风控停发中，仅通知不自动发送')
    # 1) 总开关默认关：发现+通知保留，自动发送关闭
    if str(state.get('master_switch') or 'off').strip().lower() != 'on':
        return result('skip', '', 'master_switch_off: 自动发送总开关关闭')
    # 2) 幂等：同一买家消息只处理一次
    if db_manager.auto_loop_fingerprint_exists(fp):
        return result('skip', '', 'duplicate_fingerprint: 已处理过')
    # 3) 接管暂停 30 分钟（单发送者锁）
    paused_until = db_manager.get_takeover_pause(conversation)
    if paused_until and paused_until > now_str:
        return result('skip', '', f'takeover_pause: 接管暂停至 {paused_until}')
    # 4) 单轮轮次计数（仅 send 决策占用额度；草稿转人工不受 3 会话上限影响）
    if str(state.get('round_key') or '') != round_key:
        db_manager.upsert_auto_loop_state({'round_key': round_key, 'round_count': 0})
        count = 0
    else:
        count = int(state.get('round_count') or 0)
    # 5) 意图与风控判定
    intent, escalate_reason = classify_intent(buyer_text)
    if not intent:
        return result('draft', '', f'escalate[{escalate_reason}]: 非白名单或触发转人工规则')
    # 6) 夜间只回白名单第 1 类（发货方式/多久发货）
    if (now.hour >= 23 or now.hour < 7) and intent != 'delivery':
        return result('draft', intent, 'night_policy: 夜间仅自动回复发货类，其余攒到早上')
    # 7) 台账一致性：答价/库存前必须核对；未配置在售口径则 fail-closed
    expected = payload.get('expected_on_sale')
    if expected is None:
        try:
            expected = db_manager.get_system_setting('auto_loop_expected_on_sale')
        except Exception:
            expected = None
    consistent, ledger_count = _ledger_consistent(expected)
    if not consistent and intent in ('price', 'stock'):
        return result('draft', intent, f'ledger_mismatch: 台账 {ledger_count} 件与在售口径不一致，停自动答价/库存')
    # 8) 单轮最多 3 个会话（仅限制自动发送）
    if count >= 3:
        return result('draft', intent, 'round_limit: 本轮已达 3 个会话上限')
    # 9) 决策链与回复护栏
    reply, rule = _decision_chain(buyer_text, intent, item_id, item_title)
    if not reply:
        return result('draft', intent, f'no_safe_reply[{rule}]: 无符合护栏的安全模板')
    ok, guard = evaluate_reply(reply, intent, is_custom=rule != 'whitelist_template', allowed_amounts=ledger_allowed_amounts())
    if not ok:
        return result('draft', intent, f'guard_block[{guard}]')
    # 额度占用 + 指纹预留（发送后由 record_result 更新为 sent / failed_no_retry）
    db_manager.upsert_auto_loop_state({'round_key': round_key, 'round_count': count + 1})
    db_manager.add_auto_loop_fingerprint(fp, redact(conversation, 60), intent, 'reserved')
    return result('send', intent, f'whitelist_pass[{INTENT_NAMES.get(intent, intent)}]', reply=reply, rule=rule)


def record_result(fingerprint_value: str, conversation: str, intent: str, action: str, confirmed: bool) -> None:
    """发送后回读确认：仅确认发出才记成功指纹，未确认记失败并通知人工、不重发。"""
    safe_conv = redact(conversation, 60)
    if confirmed and action in ('send', 'auto_reply_sent'):
        db_manager.add_auto_loop_fingerprint(fingerprint_value, safe_conv, intent, 'sent')
        logger.info(f'[auto_loop] SENT_OK conversation={safe_conv} intent={intent} result={action}')
    else:
        db_manager.add_auto_loop_fingerprint(fingerprint_value, safe_conv, intent, 'failed_no_retry')
        logger.warning(f'[auto_loop] SEND_UNCONFIRMED conversation={safe_conv} intent={intent} no_retry=true')
