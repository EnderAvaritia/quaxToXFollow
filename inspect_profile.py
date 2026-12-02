# -*- coding: utf-8 -*-
"""
诊断脚本：找到会弹「敏感内容警告页」的账号，并 dump 其真实 DOM 结构。
仅用于排查，不关注、不修改任何数据。输出打印到终端（不落盘）。

用法：
  python inspect_profile.py <username>        # 检查单个账号
  python inspect_profile.py --scan 60         # 从名单扫前 N 个，遇到警告页即停止并 dump
"""
import argparse
import json
import os

from playwright.sync_api import sync_playwright

from follow_x import launch, patch_context, check_logged_in, load_list, log, parse_proxy

JS_SIG = """() => {
  const body = document.body ? document.body.innerText : '';
  const hasSensitive = /potentially sensitive|sensitive content|sensitive media|Caution:|敏感内容|敏感媒体/i.test(body);
  const dialogs = [...document.querySelectorAll('[role="dialog"], [aria-modal="true"]')]
    .map(d => ({tid: d.getAttribute('data-testid') || '', text: (d.innerText || '').slice(0, 500)}));
  const testids = [...new Set([...document.querySelectorAll('[data-testid]')]
    .map(e => e.getAttribute('data-testid')))].slice(0, 100);
  const clickables = [...document.querySelectorAll('button, div[role="button"], a[role="button"]')]
    .map(e => {
      const t = (e.innerText || '').trim();
      const al = e.getAttribute('aria-label') || '';
      const tid = e.getAttribute('data-testid') || '';
      return (t || al || tid) ? {tag: e.tagName.toLowerCase(), tid, aria: al, text: t.slice(0, 80)} : null;
    }).filter(Boolean).slice(0, 100);
  return {
    url: location.href,
    title: document.title,
    loggedIn: !!document.querySelector('[data-testid="SideNav_AccountSwitcher_Button"]'),
    hasSensitive,
    bodyText: body.slice(0, 1500),
    dialogs,
    testids,
    clickables,
  };
}"""


def dump(page, sn):
    info = page.evaluate(JS_SIG)
    info["username"] = sn
    print("=" * 70)
    print("DUMP:", sn)
    print("=" * 70)
    print(json.dumps(info, ensure_ascii=False, indent=2))


def inspect_one(ctx, sn):
    page = ctx.new_page()
    page.set_default_timeout(20000)
    page.goto(f"https://x.com/{sn}", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3500)
    dump(page, sn)


def scan(ctx, names, limit):
    page = ctx.new_page()
    page.set_default_timeout(20000)
    page.goto("https://x.com/home", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2000)
    if not check_logged_in(page):
        log("未登录，请先运行：python follow_x.py --login")
        return
    subset = names[:limit]
    for i, sn in enumerate(subset, 1):
        try:
            page.goto(f"https://x.com/{sn}", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2000)
            info = page.evaluate(JS_SIG)
        except Exception as e:
            print(f"[{i}/{len(subset)}] {sn}  ERROR {e.__class__.__name__}")
            continue
        if info.get("hasSensitive") or info.get("dialogs"):
            print(f"[{i}/{len(subset)}] {sn}  >>> 命中敏感/弹窗，Dump <<<")
            dump(page, sn)
            return
        print(f"[{i}/{len(subset)}] {sn}  ok")
    print(f"扫描完 {len(subset)} 个，未发现警告页。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("username", nargs="?", help="单个要检查的用户名")
    ap.add_argument("--scan", type=int, default=0, help="从名单扫前 N 个，遇到警告页停止")
    ap.add_argument("--proxy", default=os.environ.get("X_PROXY"),
                    help="代理，如 http://host:port 或 socks5://user:pass@host:port（也可用环境变量 X_PROXY）")
    args = ap.parse_args()

    proxy = parse_proxy(args.proxy)

    with sync_playwright() as p:
        ctx = launch(p, headed=True, proxy=proxy)
        patch_context(ctx)
        try:
            if args.scan:
                scan(ctx, load_list(), args.scan)
            elif args.username:
                inspect_one(ctx, args.username.lstrip("@"))
            else:
                print("用法: python inspect_profile.py <username>  |  python inspect_profile.py --scan 60")
        finally:
            ctx.close()


if __name__ == "__main__":
    main()