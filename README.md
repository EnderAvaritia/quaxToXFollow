# quaxToXFollow · 使用说明书

> 本说明书只介绍工具的使用方法，**不包含任何账号数据、用户名、链接或登录凭据**。
> 实际数据保存在独立的导出文件中，请自行妥善保管。
>
> ⚠️ **仅兼容 QuaX 的导出格式**（`quax-YYYY-MM-DD.json` 中的 `subscriptions` 结构）；其它来源的导出文件不保证可用。

---

## 1. 简介

本工具用于把一份 **QuaX 导出的关注列表**，批量关注到你的 X（Twitter）账号。它由两部分组成：

1. **筛选表格**（网页）—— 浏览列表、取消勾选不想关注的账号，导出待关注名单。
2. **自动化脚本**（Playwright）—— 读取名单，用你的已登录浏览器逐个关注。

整个过程在你本机运行，登录凭据只保存在本地，不会上传到任何服务器。

---

## 2. 环境要求

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows / macOS / Linux |
| Python | 3.10 及以上 |
| 浏览器自动化 | Playwright（Python 版）+ Chromium |
| 网络 | 能正常访问 x.com |

若在新环境部署，先安装依赖：

```bash
pip install playwright
python -m playwright install chromium
```

> 如果系统已安装 Google Chrome，脚本会优先使用它，否则自动回退到内置 Chromium。

---

## 3. 目录与文件说明

> 下列文件均在本工具目录内。**含账号数据的文件请勿外传。**

| 文件 | 用途 | 是否含敏感数据 |
|---|---|:---:|
| `select_accounts.html` | 可勾选表格：搜索、带头像、取消不想关注的账号 | 是 |
| `follows.csv` | 完整名单表格（Excel 可打开） | 是 |
| `follow_list.txt` | 每行 `@用户名` | 是 |
| `usernames_only.txt` | 每行纯用户名（无 `@`） | 是 |
| `follow_links.html` | 点击用户名打开主页，可手动关注 | 是 |
| `follow_x.py` | 自动化关注脚本（核心） | 否 |
| `organize.py` / `make_selector.py` | 从原始导出文件生成上表文件 | 否 |
| `to_follow.txt` | 由勾选表格导出，脚本据此关注（**需你生成**） | 是 |
| `browser_profile/` | 浏览器登录态，**含 cookies，务必保密** | 是 |
| `follow_state.json` | 每个账号的处理状态，用于断点续跑 | 是 |
| `follow_log.txt` | 运行日志 | 是 |

---

## 4. 快速开始（三步）

### 第 1 步 · 筛选

1. 双击打开 `select_accounts.html`
2. 默认全选；取消勾选**不想关注**的账号（支持搜索用户名/昵称，带头像便于辨认）
3. 点 **「下载 to_follow.txt」** 导出名单
   - 存到浏览器默认下载目录、桌面或工具目录均可，脚本会自动查找

### 第 2 步 · 小批量试跑

```bash
python follow_x.py --dry-run --limit 10
```

`--dry-run` 只检测不真正关注，用来确认识别逻辑正确、不会误操作。

### 第 3 步 · 登录并正式关注

```bash
# 首次使用：弹出浏览器，手动登录 X，脚本自动检测登录成功并保存会话
python follow_x.py --login

# 正式批量关注（可断点续跑）
python follow_x.py
```

---

## 5. 命令参数（`follow_x.py`）

| 参数 | 说明 | 默认 |
|---|---|---|
| `--login` | 打开浏览器登录并保存会话 | — |
| `--dry-run` | 只检测、不真正关注 | 关闭 |
| `--limit N` | 本轮最多处理 N 个 | 全部 |
| `--min-delay X` | 两次关注之间的最短间隔（秒） | 5 |
| `--max-delay X` | 两次关注之间的最长间隔（秒） | 11 |
| `--rate-wait X` | 触发限流后每次自动等待的秒数 | 900 |
| `--rate-max-waits N` | 限流最多自动等待几次（超过才停止） | 3 |
| `--proxy URL` | 代理地址（`http://host:port` / `socks5://user:pass@host:port`），也可用环境变量 `X_PROXY` | 无 |

示例：

```bash
# 本轮只关注 50 个，间隔 6–12 秒
python follow_x.py --limit 50 --min-delay 6 --max-delay 12

# 走代理并调整限流等待策略
python follow_x.py --proxy socks5://user:pass@127.0.0.1:1080 --rate-wait 600 --rate-max-waits 5

# 代理也可用环境变量设置
# set X_PROXY=http://127.0.0.1:7890   （Windows CMD）
python follow_x.py
```

---

## 6. 运行机制

1. 读取 `to_follow.txt`，逐行解析用户名（兼容 `@名`、纯用户名、完整主页链接）。
2. 逐个打开 `https://x.com/<用户名>`。
3. 识别页面状态（**中/英文界面均支持**，优先用按钮的 `data-testid` 判定，避免语言差异）：
   - 未关注 → 点击「关注 / Follow」
   - 已关注 → 跳过
   - **敏感内容提示页**（`Caution: This profile may include potentially sensitive content` 等）→ 自动点击「继续查看 / View profile」进入主页后继续识别
   - 账号不存在 / 封禁 / 受保护 / 被屏蔽 → 跳过并记录
4. 每次操作之间随机等待，每处理一批额外暂停，降低触发风控的概率。
5. 每个账号的结果写入 `follow_state.json`，下次运行自动跳过已完成的，实现**断点续跑**。

---

## 7. 状态含义（`follow_state.json`）

| 状态 | 含义 | 下次是否重试 |
|---|---|:---:|
| `following` | 已成功关注 | 否 |
| `already` | 之前已关注过 | 否 |
| `notfound` | 账号不存在/已注销 | 否 |
| `suspended` | 账号被封禁 | 否 |
| `protected` | 账号受保护 | 否 |
| `blocked` | 你已屏蔽该账号 | 否 |
| `clicked_unverified` | 已点击但未确认关注成功 | 是 |
| `gate` | 敏感内容警告页未能展开 | 是 |
| `unknown` | 页面状态无法判定 | 是 |
| `timeout` | 加载超时 | 是 |
| `error:*` | 运行出错 | 是 |

> 「是」的状态会在下一次运行中被重新处理。

---

## 8. 断点续跑、限流与运行报告

- **断点续跑**：直接再次运行 `python follow_x.py`，已完成的会自动跳过。
- **触发限流自动等待**：当 X 提示「暂时无法关注更多 / 操作过于频繁」时，脚本会**自动等待后重试同一账号**（默认每次等 900 秒、最多 3 次，可用 `--rate-wait` / `--rate-max-waits` 调整）。超过次数才停止，下次重跑会从该账号继续。
- **登录失效**：脚本检测到跳转登录页时会停止，重新运行 `--login` 即可。
- **运行报告**：每轮结束都会在终端打印报告，并保存 `report_<时间>.txt`，分组列出：
  - ✅ 本轮成功关注的账号
  - ↩ 之前已关注过
  - ⏭ 跳过（不存在/封禁/受保护/屏蔽）
  - ⚠ 待重试（未知/超时/出错）
  - ⛔ 限流 / 登录问题

---

## 9. 风险与安全须知

1. **风控风险**：任何批量关注都可能触发 X 的风控（临时限制或更严重的处罚）。建议：
   - 先用 `--dry-run` 和 `--limit` 小批量验证；
   - 新账号务必分批进行（单日关注上限约几百个）。
2. **登录态安全**：`browser_profile/` 保存了你的登录 cookies，等同于账号访问权限。
   - **切勿外传、切勿提交到 Git、切勿上传网盘**；不需要时可直接删除该目录。
3. **账号数据**：含账号列表的文件（见第 3 节标注）属于个人数据，请勿随意分享。
4. **本工具不保存你的密码**：登录在浏览器窗口中由你本人完成，脚本只保存会话 cookies。
5. **自行承担使用后果**：请在遵守 X 服务条款的前提下使用。

---

## 10. 常见问题（FAQ）

**Q：提示找不到 `to_follow.txt`？**
A：确认已用 `select_accounts.html` 导出；文件放在工具目录、桌面或系统下载目录即可。

**Q：脚本提示未登录 / 关注时跳回登录页？**
A：运行 `python follow_x.py --login` 重新登录一次。

**Q：关注到一半停了？**
A：多半是触发限流或登录失效。查看 `follow_log.txt` / `follow_state.json`，等待后重跑即可续上。

**Q：Chromium 启动失败？**
A：执行 `python -m playwright install chromium`；或安装 Google Chrome 让脚本优先使用系统浏览器。

**Q：中文界面能识别吗？**
A：可以。识别优先基于按钮的 `data-testid`，与界面语言无关，同时兼容中英文文案。

**Q：遇到「Caution: This profile may include potentially sensitive content」提示页会怎样？**
A：脚本会自动识别该提示页并点击「继续查看 / View profile」进入主页，然后继续正常关注，不会卡住或被判为未知。

---

## 11. 重新生成名单文件

如 QuaX 导出文件有更新，可重新生成：

```bash
# 默认自动查找「上级目录」里的 quax-*.json（取最新）
python organize.py       # 生成 csv / txt / 链接页
python make_selector.py  # 生成可勾选表格 select_accounts.html

# 也可显式指定导出文件
python organize.py --src "D:\path\to\quax-2026-12-02.json"
python make_selector.py --src "D:\path\to\quax-2026-12-02.json"
```

> 生成结果含账号数据，请按第 9 节要求保管。