"""闲鱼管家实时消息推送模块。

渠道：Telegram Bot（优先）/ 企业微信群机器人（备选）。
配置存本机 push_config.json（已加入 .gitignore），日志只记状态，不记 token/webhook。
"""

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

from loguru import logger

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / 'push_config.json'

DEFAULT_CONFIG: Dict[str, Any] = {
    'enabled': False,
    'channel': 'telegram',          # telegram | wecom
    'telegram_bot_token': '',
    'telegram_chat_ids': [],        # 支持多个 chat_id（海哥、小m）
    'wecom_webhook': '',
    'proxy': 'http://127.0.0.1:10808',
}

SECRET_KEYS = ('telegram_bot_token', 'wecom_webhook')
ALERT_KEYWORDS = ['退款', '投诉', '差评', '定制', '人工', '没收到', '链接失效']
MERGE_WINDOW = 300      # 同买家 5 分钟合并窗口（秒）
COLLECT_DELAY = 2.0     # 短暂聚合时间（秒），不阻塞回复
MAX_ATTEMPTS = 3        # 首次 + 重试 2 次

_config_lock = asyncio.Lock()
_merge_state: Dict[str, Dict[str, Any]] = {}


def load_config() -> Dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
        except Exception as e:
            logger.warning(f"[push] config load failed: {type(e).__name__}")
    return cfg


def save_config(patch: Dict[str, Any]) -> Dict[str, Any]:
    """更新本地配置；空值不覆盖已保存的凭据。"""
    cfg = load_config()
    for k, v in patch.items():
        if k in SECRET_KEYS:
            if isinstance(v, str) and v.strip():
                cfg[k] = v.strip()
        elif k == 'telegram_chat_ids':
            if isinstance(v, str):
                cfg[k] = [x.strip() for x in v.replace('，', ',').split(',') if x.strip()]
            elif isinstance(v, list):
                cfg[k] = [str(x).strip() for x in v if str(x).strip()]
        elif k == 'channel':
            if v in ('telegram', 'wecom'):
                cfg[k] = v
        elif k == 'enabled':
            cfg[k] = bool(v)
        elif k == 'proxy':
            cfg[k] = str(v or '').strip()
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except Exception:
        pass
    return public_config()


def public_config() -> Dict[str, Any]:
    """返回脱敏配置，供管理页展示。"""
    cfg = load_config()
    out = {
        'enabled': bool(cfg.get('enabled')),
        'channel': cfg.get('channel', 'telegram'),
        'telegram_chat_ids': cfg.get('telegram_chat_ids', []),
        'proxy': cfg.get('proxy', ''),
        'telegram_bot_token': '',
        'wecom_webhook': '',
        'telegram_bot_token_configured': bool(cfg.get('telegram_bot_token')),
        'wecom_webhook_configured': bool(cfg.get('wecom_webhook')),
    }
    return out


def _format(event: str, data: Dict[str, Any], urgent: bool = False) -> str:
    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    account = data.get('account') or '未知账号'
    tag = '🚨【加急】' if urgent else ''
    lines = [f'{tag}闲鱼管家 · {event}', f'账号：{account}']

    if event == '新买家咨询':
        lines += [
            f'买家：{data.get("buyer") or "未知"}',
            f'商品：{data.get("item") or "未知"}',
            f'消息：{str(data.get("summary") or "")[:50]}',
        ]
        if data.get('merged_count', 1) > 1:
            lines.append(f'（5分钟内合并 {data["merged_count"]} 条消息）')
    elif event == '新订单付款':
        lines += [
            f'商品：{data.get("item") or "未知"}',
            f'金额：{data.get("amount") or "见订单"}',
            f'订单号：{data.get("order_id") or "未知"}',
        ]
        if data.get('buyer'):
            lines.append(f'买家：{data["buyer"]}')
    elif event in ('自动发货成功', '自动发货失败'):
        lines += [
            f'买家：{data.get("buyer") or "未知"}',
            f'商品：{data.get("item") or "未知"}',
            f'订单号：{data.get("order_id") or "未知"}',
            f'结果：{data.get("result") or event}',
        ]
        if urgent:
            lines.append('请立即人工介入处理！')
    elif event == '关键词告警':
        lines += [
            f'买家：{data.get("buyer") or "未知"}',
            f'商品：{data.get("item") or "未知"}',
            f'命中词：{data.get("keyword") or ""}',
            f'消息：{str(data.get("summary") or "")[:50]}',
        ]
        lines.append('请立即人工介入处理！')
    elif event == '闲鱼未读提醒':
        cnt = str(data.get('summary') or '见会话').replace('未读 ', '', 1)[:60]
        return '\n'.join([
            '闲鱼未读提醒',
            f'会话标题：{data.get("buyer") or "未知会话"}',
            f'未读数：{cnt}',
            f'时间：{stamp}',
        ])
    elif event == '闲鱼健康告警':
        return '\n'.join([
            '🚨 闲鱼健康告警',
            str(data.get('summary') or '发现异常信号')[:400],
            f'时间：{stamp}',
        ])
    elif event == '闲鱼人工待办':
        return '\n'.join([
            '闲鱼人工待办（自动发送未执行）',
            f'会话标题：{data.get("buyer") or "未知会话"}',
            f'说明：{str(data.get("summary") or "见事件台账")[:200]}',
            f'时间：{stamp}',
        ])
    elif event == '测试推送':
        lines.append('这是一条测试通知，收到即表示推送链路正常。')
    else:
        for k, v in data.items():
            lines.append(f'{k}：{v}')

    lines.append(f'时间：{stamp}')
    text = '\n'.join(lines)
    if urgent and cfg_channel() == 'wecom':
        text = f'<font color="warning">{text}</font>'
    return text


def cfg_channel() -> str:
    return load_config().get('channel', 'telegram')


def telegram_proxy() -> Optional[str]:
    """Telegram 必须经本机 v2ray 代理出网；默认 http://127.0.0.1:10808。"""
    cfg = load_config()
    proxy = (cfg.get('proxy') or '').strip() or os.getenv('TELEGRAM_PROXY', 'http://127.0.0.1:10808').strip()
    if proxy.lower() in ('none', 'off', '0', 'false'):
        return None
    return proxy or None


async def _send_telegram(text: str) -> None:
    import aiohttp
    cfg = load_config()
    token = cfg.get('telegram_bot_token', '')
    chat_ids: List[str] = cfg.get('telegram_chat_ids') or []
    if not token or not chat_ids:
        logger.warning('[push] telegram config missing')
        return
    proxy = telegram_proxy()
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    async with aiohttp.ClientSession(trust_env=False) as session:
        for cid in chat_ids:
            payload = {'chat_id': cid, 'text': text}
            async with session.post(url, json=payload, proxy=proxy, timeout=aiohttp.ClientTimeout(total=12)) as resp:
                if resp.status != 200:
                    raise RuntimeError(f'telegram_http_{resp.status}')


async def _send_wecom(text: str) -> None:
    # 企业微信为国内接口，直连即可，不走 v2ray 代理
    import aiohttp
    cfg = load_config()
    webhook = cfg.get('wecom_webhook', '')
    if not webhook:
        logger.warning('[push] wecom config missing')
        return
    payload = {'msgtype': 'markdown', 'markdown': {'content': text}}
    async with aiohttp.ClientSession(trust_env=False) as session:
        async with session.post(webhook, json=payload, timeout=aiohttp.ClientTimeout(total=12)) as resp:
            body = await resp.text()
            if resp.status != 200 or '"errcode":0' not in body.replace(' ', ''):
                raise RuntimeError(f'wecom_http_{resp.status}')


async def _deliver(text: str, event: str, urgent: bool = False) -> bool:
    """带 2 次重试的异步投递；日志只记状态与异常类型。"""
    cfg = load_config()
    channel = cfg.get('channel', 'telegram')
    sender = _send_telegram if channel == 'telegram' else _send_wecom
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            await sender(text)
            logger.info(f'[push] result=success channel={channel} event={event} urgent={urgent} attempts={attempt}')
            return True
        except Exception as e:
            err_type = type(e).__name__
            if attempt < MAX_ATTEMPTS:
                logger.warning(f'[push] result=retry channel={channel} event={event} attempts={attempt} err={err_type}')
                await asyncio.sleep(attempt)
            else:
                logger.error(f'[push] result=failed channel={channel} event={event} attempts={MAX_ATTEMPTS} err={err_type}')
    return False


def _spawn(text: str, event: str, urgent: bool = False) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_deliver(text, event, urgent))
    except RuntimeError:
        # 同步调用方（无事件循环）用后台守护线程投递，避免静默跳过推送
        import threading
        threading.Thread(
            target=lambda: asyncio.run(_deliver(text, event, urgent)),
            daemon=True,
        ).start()


async def send_test() -> bool:
    """测试按钮：直接发送一条测试推送（不经过合并）。"""
    cfg = load_config()
    if not cfg.get('enabled'):
        logger.warning('[push] result=skipped event=test_push reason=disabled')
        return False
    text = _format('测试推送', {}, urgent=False)
    return await _deliver(text, '测试推送', urgent=False)


def _merge_key(event: str, buyer_id: str) -> str:
    return f'{event}:{buyer_id or "unknown"}'


async def _deliver_merged(items: List[tuple]) -> None:
    """把同一买家窗口内累计的消息合成一条推送。"""
    events, payloads, urgents = zip(*items)
    is_urgent = any(urgents)
    primary_event = '关键词告警' if '关键词告警' in events else '新买家咨询'
    merged = dict(payloads[-1])
    merged['merged_count'] = len(payloads)
    if len(payloads) > 1:
        merged['summary'] = ' | '.join(str(p.get('summary') or '')[:50] for p in payloads)
    if primary_event == '关键词告警':
        matched = [p.get('keyword') for p in payloads if p.get('keyword')]
        merged['keyword'] = ','.join(dict.fromkeys(matched))
    text = _format(primary_event, merged, urgent=is_urgent)
    await _deliver(text, primary_event, urgent=is_urgent)


async def _collect(key: str) -> None:
    """按买家持续消费 pending：静默 COLLECT_DELAY 后推送，窗口最长 MERGE_WINDOW 秒。"""
    while True:
        await asyncio.sleep(COLLECT_DELAY)
        state = _merge_state.get(key)
        if not state:
            return
        now = time.time()
        expired = now - state['first_ts'] >= MERGE_WINDOW
        if state['pending'] and (now - state['last_ts'] >= COLLECT_DELAY or expired):
            items = state['pending']
            state['pending'] = []
            await _deliver_merged(items)
            if expired:
                _merge_state.pop(key, None)
                return
        elif expired:
            _merge_state.pop(key, None)
            return


def _schedule_merged(event: str, data: Dict[str, Any], urgent: bool, key: str) -> None:
    """同买家 5 分钟窗口内消息合并，防刷屏；pending 由 _collect 统一消费。"""
    now = time.time()
    state = _merge_state.get(key)
    if state and now - state['first_ts'] < MERGE_WINDOW:
        state['pending'].append((event, data, urgent))
        state['last_ts'] = now
        return

    _merge_state[key] = {'first_ts': now, 'last_ts': now, 'pending': [(event, data, urgent)]}
    try:
        asyncio.get_running_loop().create_task(_collect(key))
    except RuntimeError:
        _merge_state.pop(key, None)
        logger.warning('[push] result=skipped reason=no_event_loop')


def notify(event: str, *, account: str = '', buyer: str = '', buyer_id: str = '',
           item: str = '', summary: str = '', order_id: str = '', amount: str = '',
           result: str = '', urgent: bool = False) -> None:
    """异步触发推送，绝不阻塞自动回复/发货主流程。"""
    cfg = load_config()
    if not cfg.get('enabled'):
        return
    data = {
        'account': account, 'buyer': buyer, 'buyer_id': buyer_id,
        'item': item, 'summary': summary, 'order_id': order_id,
        'amount': amount, 'result': result,
    }
    if event in ('闲鱼未读提醒', '闲鱼健康告警', '闲鱼人工待办'):
        # 本机 watcher / 自动闭环内部事件，直达群聊唤醒客服，不参与合并窗口
        text = _format(event, data, urgent=urgent)
        _spawn(text, event, urgent=urgent)
        return

    hit = [kw for kw in ALERT_KEYWORDS if kw in summary]
    if hit:
        # 关键词命中实时加急推送，不受合并窗口抑制
        data['keyword'] = hit[0]
        _spawn(_format('关键词告警', data, urgent=True), '关键词告警', urgent=True)
        return

    if event == '新买家咨询':
        _schedule_merged(event, data, urgent, _merge_key('message', buyer_id))
        return

    text = _format(event, data, urgent=urgent)
    _spawn(text, event, urgent=urgent)
