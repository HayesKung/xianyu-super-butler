#!/usr/bin/env python3
"""Read-only local watcher for Xianyu (goofish.com) IM via Chrome DevTools Protocol.

Connects to an already logged-in local Chrome started with --remote-debugging-port=9222
and a dedicated --user-data-dir. Reads unread badge counts and conversation titles only.
Never clicks, never sends messages, never reads cookies or tokens from Chrome.
New unread counts are POSTed to the local butler /browser-mode/events endpoint as
event_type=unread_alert using the local loopback token file.
"""

import argparse
import json
import msvcrt
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / 'data'
STATE_FILE = DATA_DIR / 'watcher_state.json'
LOCK_FILE = DATA_DIR / 'watcher.lock'
LOG_FILE = DATA_DIR / 'watcher.log'
TOKEN_FILE = DATA_DIR / 'browser_event_token.txt'

DEFAULT_CDP = os.getenv('WATCHER_CDP_URL', 'http://127.0.0.1:9222')
DEFAULT_IM_URL = os.getenv('WATCHER_IM_URL', 'https://www.goofish.com/im')
BUTLER_EVENTS = os.getenv('WATCHER_BUTLER_URL', 'http://127.0.0.1:8082/browser-mode/events')
BUTLER_HEALTH = os.getenv('WATCHER_BUTLER_HEALTH', 'http://127.0.0.1:8082/browser-mode/health')
EVENT_TYPE = 'unread_alert'
MAX_ALERTS_PER_RUN = 20

# Read-only DOM extraction: no DOM mutation, no clicks, no cookie access.
EXTRACT_JS = r"""
() => {
  const clean = (el) => ((el && (el.innerText || el.textContent)) || '').trim();
  const isBadgeText = (s) => /^([1-9]\d{0,2}|99\+)$/.test(s.replace(/\s+/g, ''));
  const rows = [];
  const found = [];
  const previews = [];

  const all = Array.from(document.querySelectorAll('body *'));

  // Primary pass: real goofish.com conversation rows with Ant Design badges / red dots.
  const convRows = Array.from(document.querySelectorAll('[class*="conversation-item"]'));
  for (const row of convRows) {
    const badgeEls = Array.from(row.querySelectorAll(
      '[class*="ant-badge-count"], [class*="scroll-number"], [class*="unread-badge"], [class*="ant-badge-dot"]'
    ));
    let unread = 0;
    for (const b of badgeEls) {
      const bt = clean(b).replace(/\s+/g, '');
      const bc = (typeof b.className === 'string' ? b.className : '') || '';
      if (isBadgeText(bt)) {
        unread = Math.max(unread, bt === '99+' ? 99 : parseInt(bt, 10));
      } else if (!bt && /unread|dot|count/i.test(bc) && (b.offsetParent !== null || b.getBoundingClientRect().width > 0)) {
        unread = Math.max(unread, 1);
      }
    }
    const lines = clean(row).split(/\n+/).map(s => s.trim()).filter(Boolean);
    let nickname = '';
    const nameEl = row.querySelector('div[style*="font-weight: 500"], [class*="nickname"], [class*="name"]');
    if (nameEl) nickname = clean(nameEl).split(/\n+/)[0].trim();
    if (!nickname || nickname.length > 40) {
      nickname = lines.find(s => s && !isBadgeText(s) && !/^\d{1,2}:\d{2}/.test(s)) || '未知会话';
    }
    nickname = nickname.slice(0, 60);
    const timeRe = /^(刚刚|\d+\s*分钟前|\d+\s*小时前|昨天|\d{1,2}:\d{2})$/;
    const previewTime = lines.length && timeRe.test(lines[lines.length - 1]) ? lines[lines.length - 1] : '';
    const bodyLines = previewTime ? lines.slice(0, -1) : lines;
    const preview = (bodyLines.length > 1 ? bodyLines[bodyLines.length - 1] : '').slice(0, 200);
    // Only explicit "我：" prefix; broad class matching hits ant-dr**own**down-trigger.
    const selfPreview = /^我[:：]|^(我\s)/.test(preview);
    if (nickname && nickname !== '未知会话') {
      previews.push({ nickname: nickname, preview: preview, preview_time: previewTime, self_preview: selfPreview, unread: unread });
    }
    if (!unread) continue;
    found.push({ nickname: nickname, unread: unread });
    rows.push(row);
  }

  for (const el of all) {
    if (el.children.length > 1) continue;
    const t = clean(el).replace(/\s+/g, '');
    if (!isBadgeText(t)) continue;
    const cls = (typeof el.className === 'string' ? el.className : '') || '';
    if (/price|yuan|rmb|money|age|year|day|hour|minute|second|count-total/i.test(cls)) continue;

    let row = el.parentElement;
    let rowCls = '';
    for (let i = 0; row && i < 7; i++, row = row.parentElement) {
      rowCls = (typeof row.className === 'string' ? row.className : '') || '';
      if (/chat|conversation|session|contact|message-item|msg-item|list-item|dialog|im-/i.test(rowCls) || row.tagName === 'LI') break;
    }
    if (!row || row === document.body || rows.includes(row)) continue;
    rows.push(row);

    let nickname = '';
    const candidates = Array.from(row.querySelectorAll('*'));
    for (const c of candidates) {
      if (c === el || c.contains(el)) continue;
      const cc = (typeof c.className === 'string' ? c.className : '') || '';
      if (!/name|nick|title|user|peer|contact|account/i.test(cc)) continue;
      const ct = clean(c).replace(/\s+/g, ' ');
      if (ct && ct.length <= 40 && !isBadgeText(ct) && !/^\d{1,2}:\d{2}$/.test(ct)) {
        nickname = ct;
        break;
      }
    }
    if (!nickname) {
      const attr = row.getAttribute('title') || row.getAttribute('aria-label') || '';
      if (attr && attr.length <= 40) nickname = attr.trim();
    }
    if (!nickname) {
      const lines = clean(row).split(/\n+/).map(s => s.trim()).filter(Boolean);
      for (const ln of lines) {
        if (isBadgeText(ln) || /^\d{1,2}:\d{2}$/.test(ln) || ln.length > 40) continue;
        if (/未读|拍下|付款|发货|我：|刚刚|昨天/.test(ln) && ln.length > 20) continue;
        nickname = ln;
        break;
      }
    }
    if (!nickname) nickname = '未知会话';
    if (found.some(x => x.nickname === nickname)) continue;
    const unread = t === '99+' ? 99 : parseInt(t, 10);
    found.push({ nickname: nickname.slice(0, 60), unread: unread });
  }

  // Fallback: data-unread or aria-label="N 条未读" containers
  if (!found.length) {
    for (const el of all) {
      const raw = el.getAttribute('data-unread') || '';
      const aria = el.getAttribute('aria-label') || '';
      let num = 0;
      if (/^[1-9]\d{0,2}$/.test(raw.trim())) num = parseInt(raw.trim(), 10);
      else {
        const m = aria.match(/(\d+)\s*条?(?:未读|消息)/);
        if (m) num = parseInt(m[1], 10);
      }
      if (!num) continue;
      let row = el;
      for (let i = 0; row.parentElement && i < 5; i++) {
        const rc = (typeof row.className === 'string' ? row.className : '') || '';
        if (/chat|conversation|session|contact|list-item|dialog|im-/i.test(rc)) break;
        row = row.parentElement;
      }
      if (rows.includes(row)) continue;
      rows.push(row);
      const title = row.getAttribute('title') || row.getAttribute('aria-label') ||
        clean(row).split(/\n+/).map(s => s.trim()).find(s => s && !isBadgeText(s) && s.length <= 40) || '未知会话';
      found.push({ nickname: title.slice(0, 60), unread: num });
    }
  }

  const bodyText = clean(document.body || document.documentElement);
  const shortText = bodyText.replace(/\s+/g, '');
  const loginWall = !found.length && (
    /扫码登录|登录后查看|请登录|手机淘宝扫码/.test(bodyText) ||
    (shortText.length < 120 && /登录/.test(shortText))
  );
  const riskPrompt = /滑块|安全验证|操作频繁|账号异常|访问受限|风控|警告|被限制/.test(bodyText);
  const imPageReady = /goofish\.com\/im/.test(location.href || '') &&
    (found.length > 0 || /消息|会话|全部|未读|拍下/.test(bodyText));
  return {
    conversations: found,
    previews: previews,
    title: document.title || '',
    url: location.href || '',
    login_wall: loginWall,
    risk_prompt: riskPrompt,
    im_page_ready: imPageReady,
  };
}
"""


def log(msg: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    line = f'{datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | watcher | {msg}'
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(line + '\n')
    if sys.stdout.isatty() or os.getenv('WATCHER_PRINT') == '1':
        print(line)


def acquire_lock():
    """Windows file lock to prevent overlapping scheduled runs."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_RDWR)
    try:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode('ascii'))
        return fd
    except OSError:
        os.close(fd)
        return None


def release_lock(fd) -> None:
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(fd)


def load_state() -> dict:
    if STATE_FILE.is_file():
        try:
            data = json.loads(STATE_FILE.read_text(encoding='utf-8'))
            if isinstance(data.get('last'), dict):
                if not isinstance(data.get('previews'), dict):
                    data['previews'] = {}
                return data
        except Exception:
            pass
    return {'last': {}}


def save_state(state: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, STATE_FILE)


def read_token() -> str:
    if not TOKEN_FILE.is_file():
        raise RuntimeError('local event token file missing; open butler event page once first')
    val = TOKEN_FILE.read_text(encoding='utf-8').strip()
    if len(val) < 24:
        raise RuntimeError('local event token invalid')
    return val


def open_im_page(cdp_url: str, im_url: str):
    """Connect over CDP and obtain a read-only handle to the goofish IM page."""
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url, timeout=10000)
        contexts = browser.contexts
        if not contexts:
            raise RuntimeError('no browser context found over CDP')
        ctx = contexts[0]
        page = None
        for cand in ctx.pages:
            if 'goofish.com' in (cand.url or '') or 'xiaohongshu' in (cand.url or ''):
                page = cand
                break
        if page is None:
            page = ctx.new_page()
            page.goto(im_url, wait_until='domcontentloaded', timeout=25000)
            page.wait_for_timeout(2500)
        elif im_url not in (page.url or ''):
            # Only navigate to IM home; never click or type anything.
            page.goto(im_url, wait_until='domcontentloaded', timeout=25000)
            page.wait_for_timeout(2500)
        else:
            # Refresh the read-only view to pick up latest badges.
            page.reload(wait_until='domcontentloaded', timeout=25000)
            page.wait_for_timeout(2500)
        # Conversation rows load via XHR after DOMContentLoaded; avoid false 0-unread reads.
        try:
            page.wait_for_selector('[class*="conversation-item"]', timeout=8000)
            page.wait_for_timeout(400)
        except Exception:
            pass
        return page.evaluate(EXTRACT_JS)


def post_alert(token: str, nickname: str, unread: int) -> bool:
    payload = {
        'event_type': EVENT_TYPE,
        'buyer': nickname or '未知会话',
        'item': '',
        'account': 'chrome-cdp-readonly',
        'action': EVENT_TYPE,
        'content': f'未读 {unread} 条',
        'result': f'会话={nickname or "未知会话"}; 未读数={unread}',
        'note': '本地只读监听兜底；未点击回复、未发送消息',
        'handled_by': 'watcher',
        'status': 'pending',
    }
    try:
        r = requests.post(
            BUTLER_EVENTS,
            json=payload,
            headers={'X-Browser-Event-Token': token},
            timeout=10,
        )
        if r.status_code == 200 and (r.json().get('success') or False):
            log(f'ALERT_SENT nickname={nickname} unread={unread}')
            return True
        detail = ''
        try:
            detail = str(r.json().get('detail') or '')
        except Exception:
            detail = r.text[:100]
        log(f'ALERT_FAILED status={r.status_code} nickname={nickname} detail={detail[:100]}')
        return False
    except Exception as e:
        log(f'ALERT_ERROR nickname={nickname} err={type(e).__name__}: {str(e)[:120]}')
        return False


def post_health(token: str, anomaly_type: str = '', anomaly_detail: str = '', last_buyer_message: str = '') -> bool:
    """期0 健康三信号心跳上报；仅通知，不自动重登或扫码。"""
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    payload = {
        'heartbeat': now,
        'last_buyer_message': last_buyer_message or '',
        'anomaly_type': anomaly_type or '',
        'anomaly_detail': anomaly_detail or '',
    }
    try:
        r = requests.post(
            BUTLER_HEALTH,
            json=payload,
            headers={'X-Browser-Event-Token': token},
            timeout=10,
        )
        if r.status_code == 200 and (r.json().get('success') or False):
            alerts = r.json().get('alerts') or []
            if alerts:
                log(f'HEALTH_ALERT signals={",".join(alerts)}')
            else:
                log('HEARTBEAT_OK')
            return True
        log(f'HEALTH_FAILED status={r.status_code}')
        return False
    except Exception as e:
        log(f'HEALTH_ERROR err={type(e).__name__}: {str(e)[:120]}')
        return False


def run_once(args, token: str) -> dict:
    """单轮发现；返回心跳/异常信息供主流程统一上报。"""
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    try:
        snapshot = open_im_page(args.cdp, args.url)
    except Exception as e:
        log(f'CDP_ERROR err={type(e).__name__}: {str(e)[:160]}')
        return {'anomaly_type': 'cdp_error', 'anomaly_detail': type(e).__name__}

    convs = snapshot.get('conversations') or []
    # Deduplicate by nickname inside one run, keeping max unread count.
    merged = {}
    for c in convs:
        name = str(c.get('nickname') or '未知会话').strip()[:60] or '未知会话'
        try:
            cnt = max(0, min(99, int(c.get('unread') or 0)))
        except Exception:
            continue
        if cnt > 0:
            merged[name] = max(merged.get(name, 0), cnt)

    if snapshot.get('risk_prompt'):
        log('RISK_PROMPT detected on IM page; no alert or auto-send')
        return {'anomaly_type': 'risk_prompt', 'anomaly_detail': '页面出现风控/验证提示', 'last_buyer_message': now if merged else ''}
    if snapshot.get('login_wall'):
        log('LOGIN_WALL dedicated Chrome profile not logged in to Xianyu; no alert sent')
        return {'anomaly_type': 'login_wall', 'anomaly_detail': '未登录', 'last_buyer_message': now if merged else ''}
    if not snapshot.get('im_page_ready') and not merged:
        log('PAGE_NOT_READY IM page badge area unavailable')
        return {'anomaly_type': 'badge_parse_empty', 'anomaly_detail': '角标读不到', 'last_buyer_message': ''}

    state = load_state()
    prev_last = dict(state.get('last', {}))
    prev_previews = dict(state.get('previews', {}))
    last = dict(prev_last)
    pending = [(name, cnt) for name, cnt in merged.items() if cnt > int(last.get(name, 0) or 0)]
    pending.sort(key=lambda x: (-x[1], x[0]))
    pending_names = {n for n, _ in pending[:MAX_ALERTS_PER_RUN]}

    # 第二条发现信号：未读角标为 0 但会话预览出现新消息（活跃会话自动已读、浏览器有通知）
    # 同一昵称可能有多条会话行，因此按昵称保存预览列表；人工本方消息由 runner 接管暂停兜底，不在此处误过滤。
    fresh_time = re.compile(r'^(刚刚|\d+\s*分钟前|\d{1,2}:\d{2})$')
    cur_previews = {}
    for p in (snapshot.get('previews') or []):
        name = str(p.get('nickname') or '').strip()[:60]
        if name and name not in ('未知会话', '消息', '通知消息'):
            cur_previews.setdefault(name, []).append(str(p.get('preview') or '').strip()[:200])
    preview_new = []
    for p in (snapshot.get('previews') or []):
        name = str(p.get('nickname') or '').strip()[:60]
        txt = str(p.get('preview') or '').strip()
        t = str(p.get('preview_time') or '').strip()
        if not name or name in ('未知会话', '消息', '通知消息'):
            continue
        if not txt or not fresh_time.match(t):
            continue
        if name in pending_names or name not in prev_previews:
            continue  # 首次运行只建立基线，不把历史消息当新消息
        old_list = prev_previews.get(name) or []
        if isinstance(old_list, str):
            old_list = [old_list]
        if txt not in old_list and name not in preview_new:
            preview_new.append(name)
            log(f'PREVIEW_NEW nickname={name} time={t} preview_len={len(txt)}')

    auto_targets = []
    for n in [x[0] for x in pending[:MAX_ALERTS_PER_RUN]] + preview_new:
        if n not in auto_targets:
            auto_targets.append(n)
    auto_targets = auto_targets[:MAX_ALERTS_PER_RUN]

    failed = set()
    sent = 0
    for name, cnt in pending[:MAX_ALERTS_PER_RUN]:
        if args.dry_run:
            log(f'DRY_RUN_ALERT nickname={name} unread={cnt}')
            sent += 1
            continue
        if post_alert(token, name, cnt):
            sent += 1
        else:
            failed.add(name)  # 失败保持旧状态，下一轮重试
    for name, cnt in merged.items():
        if name not in failed:
            last[name] = cnt
        elif name not in prev_last:
            last.pop(name, None)
    for old_name in list(last.keys()):
        if old_name not in merged:
            last[old_name] = 0
    state['last'] = last
    state['previews'] = cur_previews
    state['updated_at'] = now
    save_state(state)
    if not pending and not preview_new:
        log(f'NO_NEW_UNREAD conversations={len(merged)} total_unread={sum(merged.values())}')
    else:
        log(f'RUN_DONE conversations={len(merged)} new={len(pending)} sent={sent} '
            f'preview_new={len(preview_new)} auto_targets={len(auto_targets)} '
            f'dry_run={args.dry_run} auto_loop={args.auto_loop}')

    if args.auto_loop and not args.dry_run and auto_targets:
        try:
            from auto_loop_runner import run_auto_loop
            run_auto_loop(args.cdp, args.url, token, auto_targets)
        except Exception as e:
            log(f'AUTO_LOOP_ERROR err={type(e).__name__}: {str(e)[:160]}')

    return {'anomaly_type': '', 'anomaly_detail': '',
            'last_buyer_message': now if (pending or preview_new) else ''}


def main() -> int:
    ap = argparse.ArgumentParser(description='Local Xianyu unread watcher over CDP')
    ap.add_argument('--cdp', default=DEFAULT_CDP, help='Chrome CDP base URL')
    ap.add_argument('--url', default=DEFAULT_IM_URL, help='Goofish IM URL')
    ap.add_argument('--dry-run', action='store_true', help='Read and log only, do not POST')
    ap.add_argument('--auto-loop', action='store_true', help='Enable phase-1 whitelist auto-reply (master switch still required)')
    args = ap.parse_args()
    log(f'RUN_START auto_loop={args.auto_loop} dry_run={args.dry_run}')

    fd = acquire_lock()
    if fd is None:
        log('SKIP another watcher instance is running')
        return 0
    try:
        token = '' if args.dry_run else read_token()
        info = run_once(args, token)
        if not args.dry_run:
            post_health(
                token,
                anomaly_type=info.get('anomaly_type', ''),
                anomaly_detail=info.get('anomaly_detail', ''),
                last_buyer_message=info.get('last_buyer_message', ''),
            )
        return 0
    finally:
        release_lock(fd)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        log(f'FATAL err={type(exc).__name__}: {str(exc)[:160]}')
        sys.exit(1)
