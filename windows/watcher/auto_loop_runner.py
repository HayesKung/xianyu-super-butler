#!/usr/bin/env python3
"""Phase-1 auto-closed-loop executor over the already logged-in local Chrome (CDP).

Only interacts with the visible DOM of goofish.com IM (click conversation, type reply,
click send, read back messages). Never reads Chrome cookies, tokens, or credentials.
Master switch is OFF by default; all guardrails are enforced by the butler decide API.
"""

import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

DATA_DIR = Path(__file__).resolve().parents[2] / 'data'
SENT_FILE = DATA_DIR / 'auto_loop_sent.json'
BUTLER_BASE = os.getenv('WATCHER_BUTLER_BASE', 'http://127.0.0.1:8082')
MAX_CONVERSATIONS_PER_RUN = 3
TAKEOVER_MAX_AGE_MIN = 2

READ_CHAT_JS = r"""
() => {
  const clean = (el) => ((el && (el.innerText || el.textContent)) || '').trim();
  const parseAgeMin = (el, text) => {
    const timeEl = el.querySelector('[class*="time"]');
    const raw = (el.getAttribute('title') || el.getAttribute('data-time') ||
      (el.parentElement && (el.parentElement.getAttribute('title') || el.parentElement.getAttribute('data-time'))) ||
      (timeEl ? clean(timeEl) : '') || '').trim();
    const candidates = [];
    if (raw) candidates.push(raw);
    const tail = text.match(/(刚刚|\d+\s*分钟前|\d+\s*小时前|昨天|\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}|\d{1,2}:\d{2})\s*$/);
    if (tail) candidates.push(tail[1]);
    const now = Date.now();
    for (const c of candidates) {
      const s = String(c).trim();
      if (/^刚刚/.test(s)) return 0;
      let m = s.match(/^(\d+)\s*分钟前/); if (m) return parseInt(m[1], 10);
      m = s.match(/^(\d+)\s*小时前/); if (m) return parseInt(m[1], 10) * 60;
      if (/^昨天/.test(s)) return 1440;
      m = s.match(/^(\d{4})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2})/);
      if (m) {
        const dt = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]).getTime();
        return Math.max(0, Math.round((now - dt) / 60000));
      }
      m = s.match(/^(\d{1,2}):(\d{2})/);
      if (m) {
        const d = new Date(); d.setHours(+m[1], +m[2], 0, 0);
        let diff = (now - d.getTime()) / 60000;
        if (diff < 0) diff += 1440;
        return Math.round(diff);
      }
    }
    return null;
  };
  const root = document.querySelector('[class*="chat-container"], [class*="message-list"], [class*="chat-content"], [class*="im-chat"]') || document.body;
  const nodes = Array.from(root.querySelectorAll('[class*="message"], [class*="msg"], [class*="bubble"]'));
  const out = [];
  for (const el of nodes) {
    if (el.children.length > 2) continue;
    const t = clean(el).replace(/\s+/g, ' ');
    if (!t || t.length > 400) continue;
    const cls = (typeof el.className === 'string' ? el.className : '') + ' ' +
      (el.parentElement && typeof el.parentElement.className === 'string' ? el.parentElement.className : '');
    // Narrow self-bubble match: avoid broad 'own' hitting ant-dr**own**down-trigger.
    const self = /message-self|msg-self|self-msg|self-message|bubble-self|mine|my-message|from-me|right-align|chat-right|msg-right|sender-self/i.test(cls);
    out.push({ text: t, self: self, age_min: parseAgeMin(el, t) });
  }
  const risk = /滑块|安全验证|操作频繁|账号异常|访问受限|风控|警告|被限制/.test(clean(document.body || document.documentElement));
  const inputs = Array.from(document.querySelectorAll('textarea, [contenteditable="true"], input[type="text"]'))
    .filter(e => e.offsetParent !== null);
  return { messages: out.slice(-12), risk: risk, input_count: inputs.length };
}
"""


def log(msg: str) -> None:
    line = f'{datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | auto_loop | {msg}'
    with open(DATA_DIR / 'watcher.log', 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def _headers(token: str) -> dict:
    return {'X-Browser-Event-Token': token}


def _post(path: str, token: str, payload: dict) -> dict:
    r = requests.post(BUTLER_BASE + path, json=payload, headers=_headers(token), timeout=15)
    return r.json() if r.status_code == 200 else {}


def _load_sent() -> dict:
    if SENT_FILE.is_file():
        try:
            return json.loads(SENT_FILE.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {}


def _save_sent(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SENT_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, SENT_FILE)


def _sig(text: str) -> str:
    return re.sub(r'\s+', '', str(text or ''))[:120]


def _find_page(p):
    browser = p.chromium.connect_over_cdp(os.getenv('WATCHER_CDP_URL', 'http://127.0.0.1:9222'), timeout=10000)
    for ctx in browser.contexts:
        for page in ctx.pages:
            if 'goofish.com' in (page.url or ''):
                return page
    return None


def _open_conversation(page, nickname: str) -> bool:
    rows = page.locator('[class*="conversation-item"]')
    count = rows.count()
    for i in range(min(count, 40)):
        row = rows.nth(i)
        try:
            if nickname in (row.inner_text() or ''):
                row.click(timeout=5000)
                page.wait_for_timeout(1200)
                return True
        except Exception:
            continue
    return False


def _send_reply(page, text: str) -> bool:
    inputs = page.locator('[contenteditable="true"], textarea, input[type="text"]')
    for i in range(inputs.count()):
        el = inputs.nth(i)
        try:
            if not el.is_visible():
                continue
            el.click(timeout=4000)
            el.fill(text)
            page.wait_for_timeout(300)
            send_btn = page.locator('button:has-text("发送"), [class*="send-btn"], [class*="sendBtn"]')
            if send_btn.count() > 0 and send_btn.first.is_visible():
                send_btn.first.click(timeout=4000)
            else:
                el.press('Enter')
            return True
        except Exception:
            continue
    return False


def run_auto_loop(cdp_url: str, im_url: str, token: str, conversations: list) -> None:
    os.environ['WATCHER_CDP_URL'] = cdp_url
    try:
        r = requests.get(BUTLER_BASE + '/health-status', timeout=10)
        status = r.json() if r.status_code == 200 else {}
    except Exception as e:
        log(f'STATUS_ERROR err={type(e).__name__}')
        return
    if not status.get('auto_reply_enabled'):
        log('AUTO_LOOP_DISABLED master_switch=off (discovery+notify retained)')
        return
    if status.get('auto_loop', {}).get('risk_halt'):
        log('AUTO_LOOP_HALTED risk_halt=on')
        return

    sent_ledger = _load_sent()
    handled = 0
    with sync_playwright() as p:
        page = _find_page(p)
        if page is None:
            log('AUTO_LOOP_NO_PAGE goofish IM tab not found')
            return
        for nickname in conversations[:MAX_CONVERSATIONS_PER_RUN]:
            if handled >= MAX_CONVERSATIONS_PER_RUN:
                break
            snap = page.evaluate(READ_CHAT_JS)
            if snap.get('risk'):
                _post('/browser-mode/auto-loop/risk-halt', token, {'reason': 'IM 页面出现风控/滑块/验证提示'})
                log('RISK_HALT_TRIGGERED stop_auto_send=true')
                return
            if not _open_conversation(page, nickname):
                log(f'CONVERSATION_NOT_FOUND nickname={nickname[:40]}')
                continue
            snap = page.evaluate(READ_CHAT_JS)
            msgs = snap.get('messages') or []
            # 单发送者锁（收窄）：仅人工本方气泡距当前 <=2 分钟才触发 30 分钟接管暂停；
            # 历史人工消息残留不压制自动回复；时间取不到时宁可不暂停也不能误判全会话。
            takeover_hit = False
            for m in msgs:
                if not (m.get('self') and _sig(m.get('text')) not in sent_ledger):
                    continue
                age = m.get('age_min')
                if age is None:
                    log(f'TAKEOVER_SKIPPED_UNKNOWN_TIME conversation={nickname[:40]} '
                        'reason=气泡时间取不到,宁可不暂停也不能误判全会话')
                    continue
                try:
                    age_val = float(age)
                except Exception:
                    log(f'TAKEOVER_SKIPPED_UNKNOWN_TIME conversation={nickname[:40]} '
                        'reason=气泡时间格式不可解析,宁可不暂停也不能误判全会话')
                    continue
                if age_val > TAKEOVER_MAX_AGE_MIN:
                    log(f'TAKEOVER_SKIPPED_STALE conversation={nickname[:40]} age_min={age_val:g} '
                        'reason=历史人工消息残留(>2分钟)不触发暂停')
                    continue
                _post('/browser-mode/auto-loop/takeover', token, {
                    'conversation': nickname, 'reason': '检测到近2分钟内人工在本会话发出消息',
                })
                log(f'TAKEOVER_DETECTED conversation={nickname[:40]} age_min={age_val:g} pause_minutes=30')
                takeover_hit = True
                handled += 1
                break
            if takeover_hit:
                continue

            buyer_text = ''
            for m in reversed(msgs):
                if not m.get('self') and m.get('text'):
                    buyer_text = m['text']
                    break
            if not buyer_text:
                log(f'NO_BUYER_TEXT conversation={nickname[:40]}')
                continue

            try:
                import hashlib
                buyer_fp = hashlib.sha256((nickname + '|' + re.sub(r'\s+', '', buyer_text)).encode('utf-8')).hexdigest()[:32]
            except Exception:
                buyer_fp = ''

            decision = _post('/browser-mode/auto-loop/decide', token, {
                'conversation': nickname,
                'buyer_text': buyer_text,
                'fingerprint': buyer_fp,
            })
            action = decision.get('action', 'skip')
            if action == 'draft':
                _post('/browser-mode/events', token, {
                    'buyer': nickname[:60],
                    'event_type': 'draft_escalation',
                    'action': 'draft_escalation',
                    'content': f'意图={decision.get("intent") or "非白名单"}; 原因={decision.get("reason", "")}',
                    'result': '未自动发送，已生成草稿转人工',
                    'account': 'chrome-cdp-auto-loop',
                    'handled_by': 'auto_loop',
                    'status': 'pending',
                })
                log(f'DRAFT_ESCALATION conversation={nickname[:40]} reason={decision.get("reason", "")[:80]}')
                handled += 1
                continue
            if action != 'send' or not decision.get('reply'):
                log(f'SKIP conversation={nickname[:40]} reason={decision.get("reason", "")[:80]}')
                continue

            if handled > 0:
                delay = random.randint(30, 90)
                log(f'HUMANIZE_WAIT seconds={delay}')
                time.sleep(delay)

            reply = decision['reply']
            ok = _send_reply(page, reply)
            time.sleep(2.5)
            after = page.evaluate(READ_CHAT_JS)
            # 回读确认：消息气泡文本包含本次完整回复即认定发出；不重发、不猜测
            readback = any(
                _sig(reply) and _sig(reply) in _sig(m.get('text'))
                for m in (after.get('messages') or [])
            )
            confirmed = bool(ok and readback)
            _post('/browser-mode/auto-loop/result', token, {
                'fingerprint': decision.get('fingerprint') or buyer_fp,
                'conversation': nickname,
                'intent': decision.get('intent', ''),
                'action': 'auto_reply_sent' if confirmed else 'auto_reply_failed',
                'confirmed': confirmed,
                'detail': '回读确认已发出' if confirmed else '发送未回读确认，不重发',
            })
            if confirmed:
                sent_ledger[_sig(reply)] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                _save_sent(sent_ledger)
            log(f'SEND_RESULT conversation={nickname[:40]} confirmed={confirmed} intent={decision.get("intent", "")}')
            handled += 1
