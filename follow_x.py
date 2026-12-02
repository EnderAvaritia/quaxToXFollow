#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
X/Twitter bulk-follow via Playwright (persistent profile).

Usage:
  # 1) 首次登录（打开浏览器，手动登录 X，脚本自动检测登录成功并保存会话）
  python follow_x.py --login

  # 2) 执行关注（读取 to_follow.txt，逐个关注，可断点续跑）
  python follow_x.py
  python follow_x.py --limit 20        # 先试跑 20 个
  python follow_x.py --dry-run         # 只看会做什么，不真正点关注

Files:
  to_follow.txt     每行一个用户名（可带 @ 或整条 x.com 链接）
  browser_profile/  浏览器登录态（含 cookies，请勿外传）
  follow_state.json 每个账号的处理状态（用于断点续跑）
  follow_log.txt    运行日志
"""
import argparse
import json
import os
import random
import sys
import time

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

BASE = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIR = os.path.join(BASE, "browser_profile")
LIST_FILE = os.path.join(BASE, "to_follow.txt")
STATE_FILE = os.path.join(BASE, "follow_state.json")
LOG_FILE = os.path.join(BASE, "follow_log.txt")

DONE_STATES = {"following", "already", "notfound", "protected", "suspended", "blocked"}


def log(msg):
    line = time.strftime("%H:%M:%S") + "  " + msg
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def find_list_file():
    candidates = [
        LIST_FILE,
        os.path.join(BASE, "..", "to_follow.txt"),
        os.path.join(os.path.expanduser("~"), "Downloads", "to_follow.txt"),
        os.path.join(os.path.expanduser("~"), "Desktop", "to_follow.txt"),
    ]
    for c in candidates:
        c = os.path.abspath(c)
        if os.path.exists(c):
            return c
    return None


def load_list():
    path = find_list_file()
    if not path:
        sys.exit(f"[错误] 找不到 to_follow.txt。请用 select_accounts.html 导出，"
                 f"放到 {BASE} 或浏览器默认下载目录。")
    log(f"读取名单：{path}")
    names, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for raw in f:
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            if "x.com/" in s:
                s = s.split("x.com/")[-1]
            s = s.split("?")[0].strip().strip("/").lstrip("@")
            if not s:
                continue
            key = s.lower()
            if key not in seen:
                seen.add(key)
                names.append(s)
    return names


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def launch(p, headed=True):
    common = dict(
        headless=not headed,
        viewport={"width": 1280, "height": 880},
        locale="en-US",
        args=["--disable-blink-features=AutomationControlled"],
    )
    try:
        return p.chromium.launch_persistent_context(PROFILE_DIR, channel="chrome", **common)
    except Exception as e:
        log(f"[提示] 未能启动系统 Chrome({e.__class__.__name__})，改用内置 Chromium。")
        return p.chromium.launch_persistent_context(PROFILE_DIR, **common)


def patch_context(ctx):
    ctx.add_init_script(
        "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
    )


JS_LOGGED_IN = """() => {
  const sels = ['[data-testid="SideNav_NewTweet_Button"]',
                '[data-testid="SideNav_AccountSwitcher_Button"]',
                '[data-testid="AppTabBar_Home_Link"]'];
  return sels.some(s => document.querySelector(s));
}"""


def check_logged_in(page):
    try:
        return bool(page.evaluate(JS_LOGGED_IN))
    except Exception:
        return False


def do_login(ctx):
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        page.goto("https://x.com/home", wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        log(f"[警告] 打开 x.com/home 出错：{e}")
    if check_logged_in(page):
        log("已是登录状态，会话已保存在 browser_profile/。")
        return True
    log("=" * 56)
    log("请在弹出的浏览器窗口中登录你的 X 账号（用户名+密码/验证码）。")
    log("登录成功后脚本会自动检测并关闭浏览器，无需其它操作。")
    log("=" * 56)
    deadline = time.time() + 600
    while time.time() < deadline:
        if check_logged_in(page):
            log("✅ 检测到登录成功，登录态已保存。")
            page.wait_for_timeout(1500)
            return True
        page.wait_for_timeout(2000)
    log("❌ 超过 10 分钟仍未检测到登录，已退出。可重试。")
    return False


JS_DETECT = """() => {
  // 只作用于主页主栏，避免命中右侧「You might like」推荐位的关注按钮
  const primary = document.querySelector('[data-testid="primaryColumn"]') || document;

  // 0) 敏感内容警告页（emptyState）—— 优先识别，避免被主栏外的推荐关注按钮干扰
  const emptyHeader = primary.querySelector('[data-testid="empty_state_header_text"]');
  if (emptyHeader) {
    const bodyEl = primary.querySelector('[data-testid="empty_state_body_text"]');
    const txt = (emptyHeader.innerText || '') + ' ' + ((bodyEl && bodyEl.innerText) || '');
    if (/potentially sensitive|sensitive content|sensitive media|Caution:|敏感内容|敏感媒体/i.test(txt)) return 'gate';
  }

  // 1) 关注状态（限定主栏）
  const unf = primary.querySelector('[data-testid$="-unfollow"]');
  if (unf) return 'following';
  const fol = primary.querySelector('[data-testid$="-follow"]');
  if (fol) { fol.setAttribute('data-autofollow', '1'); return 'follow'; }

  // 2) 文本兜底（中英文，限定主栏）
  const els = [...primary.querySelectorAll('button, div[role="button"]')];
  const norm = e => (e.innerText || '').trim();
  const followingTexts = ['Following', 'Unfollow', 'Pending', '正在关注', '取消关注', '待处理'];
  if (els.some(e => followingTexts.includes(norm(e)))) return 'following';
  const followTexts = ['Follow', '关注'];
  const f = els.find(e => followTexts.includes(norm(e)));
  if (f) { f.setAttribute('data-autofollow', '1'); return 'follow'; }

  // 3) 异常账号状态（整页文案）
  const t = document.body ? document.body.innerText : '';
  if (/This account doesn['’]t exist|Hmm\\.\\.\\.that page doesn|此账号不存在|账号不存在|该账号不存在|找不到.{0,6}账号/i.test(t)) return 'notfound';
  if (/Account suspended|This account has been suspended|账号已被冻结|账号已停用|已冻结/i.test(t)) return 'suspended';
  if (/Tweets are protected|推文受保护|账号受保护/i.test(t)) return 'protected';
  if (/You are blocked|You['’]re blocked|你已被屏蔽|已被屏蔽/i.test(t)) return 'blocked';
  return 'unknown';
}"""

JS_RATE_LIMIT = """() => {
  const t = document.body ? document.body.innerText : '';
  return /unable to follow more people|You are unable to follow|reached the limit|try again later|Rate limit|无法关注更多|关注数.{0,6}上限|操作过于频繁|请稍后重试/i.test(t);
}"""

JS_NOW_FOLLOWING = """() => {
  const primary = document.querySelector('[data-testid="primaryColumn"]') || document;
  if (primary.querySelector('[data-testid$="-unfollow"]')) return true;
  const els = [...primary.querySelectorAll('button, div[role="button"]')];
  const norm = e => (e.innerText || '').trim();
  return els.some(e => ['Following', 'Unfollow', '正在关注', '取消关注'].includes(norm(e)));
}"""

# 敏感内容警告页：标记「继续查看」按钮（empty_state_button_text 是语言无关的稳定标识）
JS_GATE_CLICK = """() => {
  const primary = document.querySelector('[data-testid="primaryColumn"]') || document;
  let btn = primary.querySelector('[data-testid="empty_state_button_text"]');
  if (!btn) {
    const labels = ['Yes, view profile', 'View profile', 'View Profile',
                    '是，查看个人资料', '查看个人资料', '查看主页', '查看个人主页', '仍要查看', '继续查看', '继续访问'];
    const els = [...primary.querySelectorAll('button, div[role="button"]')];
    btn = els.find(e => labels.includes((e.innerText || '').trim()));
  }
  if (!btn) return false;
  btn.setAttribute('data-gateclick', '1');
  return true;
}"""


def dismiss_sensitive_gate(page):
    """若处于敏感内容警告页，点击「继续查看 / Yes, view profile」进入主页。"""
    try:
        if not page.evaluate(JS_GATE_CLICK):
            return False
        page.click('[data-gateclick="1"]', timeout=5000)
        page.wait_for_timeout(2200)
        return True
    except Exception:
        return False


def follow_one(page, sn, state, dry_run):
    page.goto(f"https://x.com/{sn}", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(1800)

    url = page.url.lower()
    # 被重定向到登录页 => 掉登录
    if "/login" in url or "/i/flow/login" in url:
        return "logged_out"
    # 被重定向离开该账号主页 => 账号不可解析（不存在/改名）
    if sn.lower() not in url:
        return "notfound"

    status = page.evaluate(JS_DETECT)

    # 敏感内容警告页：先点「继续查看」，再重新识别（最多尝试 2 次）
    if status == "gate":
        for _ in range(2):
            if not dismiss_sensitive_gate(page):
                break
            status = page.evaluate(JS_DETECT)
            if status != "gate":
                break
        if status == "unknown":
            page.wait_for_timeout(1500)
            status = page.evaluate(JS_DETECT)

    if status == "follow":
        if dry_run:
            return "would_follow"
        page.click('[data-autofollow="1"]')
        page.wait_for_timeout(1400)
        if page.evaluate(JS_NOW_FOLLOWING):
            return "following"
        if page.evaluate(JS_RATE_LIMIT):
            return "rate_limited"
        return "clicked_unverified"

    return status  # following / notfound / suspended / protected / blocked / unknown


def do_follow(ctx, limit=None, dry_run=False, min_delay=5.0, max_delay=11.0):
    names = load_list()
    state = load_state()
    if limit:
        todo = [n for n in names if state.get(n) not in DONE_STATES][:limit]
        preview = todo
    else:
        preview = [n for n in names if state.get(n) not in DONE_STATES]

    log(f"名单共 {len(names)} 个，待处理 {len(preview)} 个"
        + ("（dry-run，不会真正关注）" if dry_run else ""))

    page = ctx.new_page()
    page.set_default_timeout(20000)

    # 掉登录预检
    page.goto("https://x.com/home", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2000)
    if not check_logged_in(page):
        log("❌ 未检测到登录态，请先运行：python follow_x.py --login")
        return

    counts = {}
    idx = 0
    total = len(preview)
    for i, sn in enumerate(preview, 1):
        try:
            res = follow_one(page, sn, state, dry_run)
        except PWTimeout:
            res = "timeout"
        except Exception as e:
            res = f"error:{e.__class__.__name__}"

        counts[res] = counts.get(res, 0) + 1

        if res == "rate_limited":
            log(f"⛔ 触发 X 关注限流，已停止。稍后（几小时后）重跑会自动跳过已关注的。")
            save_state(state)
            break
        if res == "logged_out":
            log(f"⛔ 登录态失效，已停止。请重新运行 --login。")
            save_state(state)
            break

        # 记录本次结果；非 DONE_STATES 的状态下次会自动重试
        state[sn] = res
        save_state(state)

        tag = {
            "following": "✅ 已关注", "already": "↩︎ 已关注过",
            "notfound": "✖ 账号不存在", "suspended": "✖ 已封禁",
            "protected": "🔒 受保护", "blocked": "✖ 被你屏蔽",
            "would_follow": "→ 将关注", "clicked_unverified": "⚠ 已点击待确认",
            "gate": "🔒 敏感内容页未能展开", "unknown": "？状态未知", "timeout": "⏱ 超时",
        }.get(res, f"⚠ {res}")
        log(f"[{i}/{total}] @{sn}  {tag}")

        if dry_run:
            delay = 0.3
        else:
            delay = random.uniform(min_delay, max_delay)
            if i % 40 == 0:
                log("…每 40 个暂停 30-60 秒，降低风控概率…")
                delay += random.uniform(30, 60)
        if i < total:
            page.wait_for_timeout(int(delay * 1000))

    log("—— 本轮完成 ——")
    log("结果统计: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    done = sum(1 for n in names if state.get(n) in DONE_STATES)
    log(f"累计已处理 {done}/{len(names)}，其余可稍后重跑续上。")
    log(f"详细状态见 {STATE_FILE}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true", help="打开浏览器登录并保存会话")
    ap.add_argument("--limit", type=int, default=None, help="本轮最多处理多少个")
    ap.add_argument("--dry-run", action="store_true", help="只检测不真正关注")
    ap.add_argument("--min-delay", type=float, default=5.0)
    ap.add_argument("--max-delay", type=float, default=11.0)
    args = ap.parse_args()

    with sync_playwright() as p:
        ctx = launch(p, headed=True)
        patch_context(ctx)
        try:
            if args.login:
                ok = do_login(ctx)
                sys.exit(0 if ok else 1)
            else:
                do_follow(ctx, limit=args.limit, dry_run=args.dry_run,
                          min_delay=args.min_delay, max_delay=args.max_delay)
        finally:
            ctx.close()


if __name__ == "__main__":
    main()