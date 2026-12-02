import argparse
import glob
import io
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def find_src(arg):
    """确定源 JSON：优先 --src；否则自动查找上级目录的 quax-*.json（取最新）。"""
    if arg:
        p = os.path.abspath(arg)
        if not os.path.exists(p):
            sys.exit(f"[错误] 找不到指定文件：{p}")
        return p
    parent = os.path.dirname(BASE)
    cands = sorted(glob.glob(os.path.join(parent, "quax-*.json")))
    if not cands:
        sys.exit("[错误] 未找到 quax-*.json，请用 --src 指定导出文件路径")
    return cands[-1]


HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>选择要关注的账号</title>
<style>
  :root{
    --bg:#0f1419; --card:#16202a; --line:#2a3642; --txt:#e7e9ea;
    --muted:#8b98a5; --blue:#1d9bf0; --green:#00ba7c; --red:#f4212e;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--txt);
    font-family:system-ui,"Segoe UI",Roboto,Arial,sans-serif;font-size:14px}
  header{position:sticky;top:0;z-index:20;background:rgba(15,20,25,.95);
    backdrop-filter:blur(8px);border-bottom:1px solid var(--line);padding:14px 20px}
  h1{font-size:18px;margin:0 0 10px}
  .toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
  input[type=search]{flex:1;min-width:200px;background:#202e3a;border:1px solid var(--line);
    color:var(--txt);padding:9px 12px;border-radius:999px;outline:none}
  input[type=search]:focus{border-color:var(--blue)}
  button{cursor:pointer;border:none;border-radius:999px;padding:9px 16px;font-weight:600;
    font-size:13px;transition:.15s;white-space:nowrap}
  .b-ghost{background:#202e3a;color:var(--txt);border:1px solid var(--line)}
  .b-ghost:hover{background:#27394a}
  .b-primary{background:var(--blue);color:#fff}
  .b-primary:hover{background:#1a8cd8}
  .b-green{background:var(--green);color:#fff}
  .b-green:hover{background:#00a06a}
  .counter{color:var(--muted);font-size:13px;margin-left:auto;white-space:nowrap}
  .counter b{color:var(--green);font-size:15px}
  .counter .excl{color:var(--red)}
  main{padding:8px 12px 80px;max-width:1100px;margin:0 auto}
  .row{display:flex;align-items:center;gap:14px;padding:10px 12px;border-radius:12px;
    border:1px solid transparent;transition:.1s}
  .row:hover{background:var(--card);border-color:var(--line)}
  .row.off{opacity:.4}
  .row.off .name,.row.off .handle{text-decoration:line-through}
  .chk{width:20px;height:20px;accent-color:var(--green);cursor:pointer;flex:none}
  .avatar{width:46px;height:46px;border-radius:50%;object-fit:cover;flex:none;background:#2a3642}
  .who{min-width:0;flex:1}
  .name{font-weight:700;display:flex;align-items:center;gap:4px;
    overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .handle{color:var(--muted)}
  .vf{color:var(--blue);font-size:13px}
  .open{color:var(--muted);text-decoration:none;font-size:12px;border:1px solid var(--line);
    padding:5px 10px;border-radius:999px;flex:none}
  .open:hover{color:var(--blue);border-color:var(--blue)}
  .empty{color:var(--muted);text-align:center;padding:40px}
  #toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%) translateY(20px);
    background:var(--green);color:#fff;padding:12px 22px;border-radius:999px;font-weight:700;
    opacity:0;pointer-events:none;transition:.25s;z-index:99}
  #toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
  @media(max-width:560px){.open{display:none}.name{font-size:13px}}
</style>
</head>
<body>
<header>
  <h1>选择要关注的账号</h1>
  <div class="toolbar">
    <input type="search" id="search" placeholder="搜索用户名或昵称…">
    <button class="b-ghost" id="selectAll">全选</button>
    <button class="b-ghost" id="selectNone">全不选</button>
    <button class="b-primary" id="copyBtn">复制已选名单</button>
    <button class="b-green" id="downloadBtn">下载 to_follow.txt</button>
    <span class="counter" id="counter"></span>
  </div>
</header>
<main id="list"></main>
<div id="toast"></div>

<script>
const DATA = __DATA__;
const storeKey = "tw_follow_select_v1";

// selection: map sn -> true/false ; default true
let sel = {};
try { sel = JSON.parse(localStorage.getItem(storeKey) || "{}"); } catch(e){ sel = {}; }
function isOn(sn){ return sel[sn] !== false; }

const listEl = document.getElementById("list");
const counterEl = document.getElementById("counter");
const searchEl = document.getElementById("search");

function save(){ localStorage.setItem(storeKey, JSON.stringify(sel)); }

function render(filter){
  const q = (filter || "").trim().toLowerCase();
  listEl.innerHTML = "";
  let shown = 0;
  for (const it of DATA){
    if (q && !(it.sn.toLowerCase().includes(q) || it.name.toLowerCase().includes(q))) continue;
    shown++;
    const on = isOn(it.sn);
    const row = document.createElement("div");
    row.className = "row" + (on ? "" : " off");
    row.innerHTML = `
      <input type="checkbox" class="chk" ${on ? "checked" : ""}>
      <img class="avatar" loading="lazy" src="${it.img}" alt="">
      <div class="who">
        <div class="name">${escapeHtml(it.name)} ${it.verified ? '<span class="vf">✔</span>' : ""}</div>
        <div class="handle">@${it.sn}</div>
      </div>
      <a class="open" href="https://x.com/${it.sn}" target="_blank" rel="noopener">打开主页</a>`;
    const chk = row.querySelector(".chk");
    chk.addEventListener("change", () => {
      sel[it.sn] = chk.checked;
      row.classList.toggle("off", !chk.checked);
      save(); updateCounter();
    });
    listEl.appendChild(row);
  }
  if (!shown) listEl.innerHTML = '<div class="empty">没有匹配的账号</div>';
  updateCounter();
}

function escapeHtml(s){
  return (s||"").replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}

function selected(){
  return DATA.filter(it => isOn(it.sn)).map(it => it.sn);
}

function updateCounter(){
  const total = DATA.length;
  const n = selected().length;
  counterEl.innerHTML = `已选 <b>${n}</b> / ${total}，排除 <span class="excl">${total-n}</span>`;
}

function toast(msg){
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(t._t); t._t = setTimeout(()=>t.classList.remove("show"), 1800);
}

document.getElementById("selectAll").addEventListener("click", ()=>{
  DATA.forEach(it => sel[it.sn] = true); save(); render(searchEl.value); toast("已全选");
});
document.getElementById("selectNone").addEventListener("click", ()=>{
  DATA.forEach(it => sel[it.sn] = false); save(); render(searchEl.value); toast("已全不选");
});
document.getElementById("copyBtn").addEventListener("click", async ()=>{
  const list = selected();
  const text = list.map(s => "@" + s).join("\n");
  try {
    await navigator.clipboard.writeText(text);
    toast(`已复制 ${list.length} 个账号到剪贴板`);
  } catch(e){
    const ta = document.createElement("textarea");
    ta.value = text; document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove();
    toast(`已复制 ${list.length} 个账号`);
  }
});
document.getElementById("downloadBtn").addEventListener("click", ()=>{
  const list = selected();
  const text = list.join("\n") + "\n";
  const blob = new Blob([text], {type:"text/plain;charset=utf-8"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "to_follow.txt";
  document.body.appendChild(a); a.click();
  setTimeout(()=>{ URL.revokeObjectURL(a.href); a.remove(); }, 100);
  toast(`已下载 to_follow.txt（${list.length} 个）`);
});
searchEl.addEventListener("input", ()=>render(searchEl.value));

render("");
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="从 QuaX 导出 JSON 生成可勾选筛选表格 select_accounts.html")
    ap.add_argument("--src", help="QuaX 导出 JSON 路径（默认自动查找上级目录的 quax-*.json）")
    args = ap.parse_args()

    src = find_src(args.src)
    print("source:", src)

    with io.open(src, encoding="utf-8") as f:
        subs = json.load(f)["subscriptions"]

    subs.sort(key=lambda x: (-int(x.get("verified") or 0), x["screen_name"].lower()))

    items = []
    for x in subs:
        img = (x.get("profile_image_url_https") or "").replace("_normal.", "_200x200.")
        items.append({
            "sn": x["screen_name"],
            "name": x.get("name") or "",
            "verified": int(x.get("verified") or 0),
            "img": img,
        })

    data_json = json.dumps(items, ensure_ascii=False)
    html = HTML_TEMPLATE.replace("__DATA__", data_json)

    out = os.path.join(BASE, "select_accounts.html")
    with io.open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print("written:", out, "items:", len(items))


if __name__ == "__main__":
    main()