import json
import csv
import io
import os

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(BASE), "quax-2026-12-02.json")

with io.open(SRC, encoding="utf-8") as f:
    data = json.load(f)

subs = data["subscriptions"]

# Sort: verified first, then alphabetical by screen_name
subs.sort(key=lambda x: (-int(x.get("verified") or 0), x["screen_name"].lower()))

# 1) CSV
csv_path = os.path.join(BASE, "follows.csv")
with io.open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["screen_name", "name", "verified", "in_feed", "profile_url"])
    for x in subs:
        w.writerow([
            x["screen_name"],
            x["name"],
            x.get("verified", 0),
            x.get("in_feed", 0),
            f"https://x.com/{x['screen_name']}",
        ])

# 2) Plain list of usernames (@name), one per line
txt_path = os.path.join(BASE, "follow_list.txt")
with io.open(txt_path, "w", encoding="utf-8") as f:
    for x in subs:
        f.write("@" + x["screen_name"] + "\n")

# 3) Bare usernames (no @) - some tools need this
bare_path = os.path.join(BASE, "usernames_only.txt")
with io.open(bare_path, "w", encoding="utf-8") as f:
    for x in subs:
        f.write(x["screen_name"] + "\n")

# 4) Clickable HTML for manual following
html_path = os.path.join(BASE, "follow_links.html")
rows = []
for i, x in enumerate(subs, 1):
    name = (x["name"] or "").replace("<", "&lt;").replace(">", "&gt;")
    check = "&#10004;" if x.get("verified") else ""
    rows.append(
        f'<tr><td>{i}</td><td><a href="https://x.com/{x["screen_name"]}" target="_blank">'
        f'@{x["screen_name"]}</a></td><td>{name}</td><td>{check}</td></tr>'
    )
html = f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<title>Twitter 关注导入清单 ({len(subs)})</title>
<style>
body{{font-family:system-ui,Arial,sans-serif;margin:24px;background:#fafafa;color:#222}}
table{{border-collapse:collapse;width:100%;max-width:900px;background:#fff}}
th,td{{border:1px solid #ddd;padding:8px 10px;text-align:left;font-size:14px}}
th{{background:#1d9bf0;color:#fff;position:sticky;top:0}}
tr:nth-child(even){{background:#f5f8fa}}
a{{color:#1d9bf0;text-decoration:none}} a:hover{{text-decoration:underline}}
.bar{{margin-bottom:16px}}
</style></head><body>
<h2>Twitter 关注导入清单（共 {len(subs)} 个账号）</h2>
<div class="bar">点击用户名打开主页 → 点 Follow。已按「认证 → 字母」排序。</div>
<table><thead><tr><th>#</th><th>用户名</th><th>昵称</th><th>认证</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody></table></body></html>
"""
with io.open(html_path, "w", encoding="utf-8") as f:
    f.write(html)

verified = sum(1 for x in subs if x.get("verified"))
in_feed = sum(1 for x in subs if x.get("in_feed"))
print(f"OK  total={len(subs)} verified={verified} in_feed={in_feed}")
print("files:")
for p in [csv_path, txt_path, bare_path, html_path]:
    print("  ", p)