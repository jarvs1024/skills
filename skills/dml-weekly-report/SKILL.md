---
name: dml-weekly-report
description: >-
  Log work entries to a weekly Markdown journal and produce a copy-ready
  Markdown weekly report on demand. Triggers: 记一笔, 写周报, 出周报, 把昨天那条
  改成..., delete/edit requests. Author is an SSD test engineer; polish
  professionally but never fabricate. Default data root is
  ~/Documents/WeeklyNotes/, with two subdirs: notes/ and reports/ (no logs/,
  no HTML file output). The user can switch the per-session data root in-chat with
  phrases like 用 [path] 当根目录 or 切回默认, supporting arbitrary paths
  such as an Obsidian vault at
  /Users/jarvs/Documents/obsidian-notes/WeeklyNotes. Primary output: a single
  .md report under the current session root reports/ directory — no xlsx; the
  report body is styled HTML tables (light-blue header, thin grey borders,
  white data rows) and the headings carry a color accent, so the md looks like
  the company report and the text can still be copied and sent as-is.
---

# dml-weekly-report

## Overview

Log short work activities into a per-week Markdown journal, then compile the journal into a single Markdown weekly report on demand. Two product surfaces: a passive logger (every message is checked) and an active generator (triggered by "写周报" / "generate weekly report").

## 会话开场 · 确认数据根 (新会话第一件事)

**在记第一笔 / 写第一份周报之前**, 确认数据根. 这是**每个会话只做一次**的检查, 之后不要反复问.

判定 + 行动 (完整规则 + 回显模板见 `references/commands.md` "On session start"):

| `WEEKLY_NOTES_DIR` | 行动 |
|---|---|
| **已设** | 直接用 env, 主动回显一次"当前根: <abs> (来源: env)", 让用户知道读/写去哪. 不再问. |
| **未设** | 提示用户配置 (mac/linux/windows 各一行), **同时**告知会暂时用平台默认 `~/Documents/WeeklyNotes`; 等用户回 "好/默认" 或直接发工作内容 → 走默认; 给路径 → 切. |
| **本会话已说过 `用 <路径> 当根目录`** | 跳过检查, 走已切好的根. |

**不打断原则**: 如果用户**第一句直接是工作内容** (例: "刚跟硬件组对 X"), 不要先问根, 直接 logging; 在 echo 末尾加一句"本周用了默认根, 要换路径说 `用 [path] 当根目录`" 即可.

**会话级状态**: 本节检查的状态 (根路径 + 来源 env/默认/会话覆盖) 整个会话保持, 不再重新探测.

## 开篇示例 (新会话第一屏必读)

> **重要**: 这是**示例数据**, 帮助新会话快速理解 "记录 / 写周报 / 编辑" 三类操作长啥样.
> 详细场景 + 完整对话走查见 [`references/example-week.md`](references/example-week.md).

**三种典型场景一图速览**:

| 场景 | 用户第一句 | LLM 走的流程 |
|---|---|---|
| 记录工作 | "刚跟硬件组对 X" | logging (分类 → 路由日期 → 追加) |
| 写周报 | "写周报" | generate (反问日期 → 归并 3-5 类 → 润色 → 用户确认 → 写 md) |
| 编辑/删除 | "把昨天那条 X 改成 Y" / "刚才那条删掉" | editing (搜原文 → 展示 → 确认 → 改) |

要看完整对话示例 (含时间戳、文件路径、回显格式) → 读 `references/example-week.md`.

## Data layout

### 平台默认根 (无任何覆盖时)

- **macOS / Linux**: `~/Documents/WeeklyNotes/`
- **Windows**: `%USERPROFILE%\Documents\WeeklyNotes\` (即 `C:\Users\<用户>\Documents\WeeklyNotes\`)

### 三种覆盖方式 (优先级从高到低)

1. **会话级覆盖 (推荐)**: 用户在本会话内说 `用 <路径> 当根目录` →
   后续所有 read/write/回显都走该路径。**会覆盖环境变量**。说 `切回默认` 还原。
   详见 `references/commands.md` "Set / change data root" 一节。
2. **环境变量**: `export WEEKLY_NOTES_DIR=/path/to/your/root` (macOS/Linux) 或
   `set WEEKLY_NOTES_DIR=...` (Windows)。脚本 (`scripts/paths.py`) 直接读这个。
   在没有会话级覆盖时, env 兜底。
3. **不推荐**: 改 `scripts/paths.py` 默认值 — 影响所有用户。

**"切回默认" 的语义**: 清除会话级覆盖, 回到 env (若存在) 或平台默认。
换句话说, env 仍然算一种"默认"。例如:

- `WEEKLY_NOTES_DIR=~/A/B unset` + 说过 "用 ~/C/D 当根目录" → "切回默认" → `~/A/B`
- 无 env + 说过 "用 ~/C/D 当根目录" → "切回默认" → 平台默认 `~/Documents/WeeklyNotes`
- 无 env + 从未切过 → "切回默认" 是 no-op

会话级覆盖 = 概念上的 `WEEKLY_NOTES_DIR` 临时设置, **不影响脚本默认值**, 也不持久化;
关闭会话后 env (若在) 自动恢复, 没设 env 就回到平台默认。

### 常见路径示例

- 纯周报: `~/Documents/WeeklyNotes` (默认)
- Obsidian 风格: `~/Documents/obsidian-notes/WeeklyNotes`
  (或 `~/Documents/ObsidianVault/WeeklyNotes`)
- Worktree 多项目: `~/work/project-a/notes/weekly`
- 加密目录: `~/Documents/Encrypted/WeeklyNotes`

布局 (所有 read/write 都相对**当前会话根**):

```
<root>/
├── notes/YYYY-MM-Www.md          # 流水账,每周一个文件,按"## MM/DD 周X"分小节
└── reports/YYYY-MM-Www/
    └── 周报-YYYY-MM-Www.md       # 主输出 (纯 md,正文是带样式的 HTML 表格)
```

`scripts/paths.py` 提供 `data_root()` / `notes_dir()` / `reports_dir()` / `ensure_dirs()`,跨平台一致。**会话级覆盖**在 LLM 这一层体现 (LLM 决定读写哪个绝对路径), 脚本本身仍读 `WEEKLY_NOTES_DIR` 环境变量。

Week boundaries: **Friday → next Thursday** (7 calendar days). The Thursday of the target week is the report's "as-of" date.

### Windows 注意事项

- 无第三方依赖,纯标准库 (Python 3.8+)
- 终端: 用 Windows Terminal / PowerShell 7+, 旧版 cmd.exe 中文输出会乱码
- 写文件用 UTF-8, 原子写 (`.tmp` + `os.rename`)

## 流水账文件格式 (重要,新会话必读)

**记录工作**和**写周报**都围绕同一种文件结构。如果新会话不知道文件长啥样,先看这里。

### 文件位置与命名

- 目录: `<当前会话根>/notes/`
  - 平台默认: macOS / Linux `~/Documents/WeeklyNotes/notes/`; Windows `%USERPROFILE%\Documents\WeeklyNotes\notes\`
  - 用户切过路径时 (例如 Obsidian 风格), 读/写新根下的 `notes/`
- 命名: **`YYYY-MM-Www.md`**,其中 `YYYY-MM-Www` 是 ISO 周编号
  - 例: 2026 年 6 月第 25 周 → `2026-06-W25.md`
  - ISO 周计算: 用 `python3 -c "from datetime import date; d=date(2026,6,19); print(f'{d.isocalendar()}')"` 验证
  - **本周** (按 6/19 周五算) 对应 `2026-06-W25.md`

### 文件结构 (严格遵循,否则写周报步骤会读不到)

```markdown
# 2026 第 25 周 (6/15 ~ 6/21)             ← 文件头, 周的日历范围 (只读, 不修改)

## 6/15 周一                                ← 日期小节, 必填字段
- 10:00 跟硬件组对 FW trim 状态机问题       ← 工作条目, 必填时间戳 + 内容
- 14:30 写 fio 随机写 latency 脚本,支持顺序/随机/混合三种负载

## 6/16 周二
- 09:00 跑 3 块样品 P99 latency 回归,发现 2 个异常值
  - 进度:进行中                          ← 可选: 进度子项
  - 风险:无                              ← 可选: 风险子项
- 15:00 提 issue #412(P99 异常)、#413(回归脚本报错)

## 6/19 周五
- 21:47 测试固件 3.1 版本,新增 10 个问题,1 个问题阻塞(原因:fw init 命令不可用)
- 22:06 BIB_V1.4.3 版本适配 154 转测,新命令改动自动化适配和测试,开始 bics8 兼容性测试
  - 进度:20%
  - 风险:fw 初始化有 bug,柱塞部分测试
```

### 关键约定

1. **文件头** (第一行 `# 2026 第 X 周 (...)`): 标记本周日历范围, **LLM 写日志时不修改, 只读**
2. **日期小节** (`## MM/DD 周X`):
   - MM/DD 格式, 不补零 (用 `6/19` 不是 `06/19`)
   - 周X 必填: 周一/周二/.../周日
   - 同一天可多个小节
3. **工作条目** (`- HH:MM <内容>`):
   - 时间戳必填 (24 小时制)
   - 自由文本描述做了什么、产出了什么
   - 可以含**版本号 / issue 号 / PR 号 / 文档版本**这些 ID
4. **进度 / 风险子项** (缩进 `- 进度:` / `- 风险:`):
   - 可选, 有就写, 没有就跳过
   - 一条 entry 最多一组 (进度+风险)
5. **空白 / 注释行** 用纯文本, 不要用 HTML 或 markdown 表格 (会污染)

### 写周报时, 读哪些文件?

按报告的"本周四"反推窗口:

| 报告的本周四 | 本周窗口 | 要读的流水账文件 |
|---|---|---|
| 2026-06-11 (W24) | 2026-06-05 ~ 2026-06-11 | `2026-06-W23.md` (Fri~Sun 部分) + `2026-06-W24.md` (Mon~Thu) |
| 2026-06-18 (W25) | 2026-06-12 ~ 2026-06-18 | `2026-06-W24.md` (Fri~Sun 部分) + `2026-06-W25.md` (Mon~Thu) |
| 2026-06-25 (W26) | 2026-06-19 ~ 2026-06-25 | `2026-06-W25.md` (Fri~Sun 部分) + `2026-06-W26.md` (Mon~Thu) |

**注意跨年**: 例 W01 + W52 跨年时, 两个流水账文件都读。

**找不到文件怎么办**:

- 目标周文件不存在 → 用空模板初始化 (`# 2026 第 X 周 (...)\n\n(无记录)\n`)
- 上周五的文件不存在 → 跳过 Fri~Sun 段, 只读 Mon~Thu

## Decision tree (apply on every user message)

1. Is the message empty, pure punctuation, or pure emoji? → Reject. Reply: "消息为空,没有要记的内容"
2. Does it trigger a special command? → See `references/commands.md`
3. Otherwise treat as a **work log entry** → See `references/logging.md`

## Quick workflow — log a work entry

1. Parse the message into 1..N entries per `references/logging.md` "Parse the message" (strip 引导语; split on 序号标记 `1、`/`1.`、`。`, `；` when separating items, `\n`, "上午/下午")
2. Classify each entry per `references/content-classifier.md` (work / non-work / mixed / too long / too short / duplicate)
3. Resolve the target **date** — look for "昨天 / 今天 / 上周五 / YYYY-MM-DD". If explicit date > 7 days from today, ask "要记到 N 月 N 日(超过本周),记到对应周吗?" 补记历史的时间戳规则见 `references/logging.md` "Resolve the target date"
4. Compute the ISO week filename: `YYYY-MM-Www.md`
5. Read the file (or initialize if missing); append under `## MM/DD 周X`; atomic write via `.tmp` + `rename`
6. Echo: `📒 已记 N 条 → <当前会话根>/notes/YYYY-MM-Www.md` (例如 Obsidian 模式: `/Users/jarvs/Documents/obsidian-notes/WeeklyNotes/notes/...`)
7. After logging, run the **post-log follow-up** (含**跨条目状态继承检查**: 新条目若推进/覆盖了同主题旧条目的进度/风险, 回显提示并等确认后再改旧条目) from `references/logging.md`

## Quick workflow — generate weekly report

Triggered by "写周报" / "出周报" / "生成本周周报" / "generate weekly report".

1. **Ask the target week first** (never assume). Default options:
   - 本周 ({本周起始} ~ {本周结束})
   - 上周 ({上周起始} ~ {上周结束}) — for Thursday-evening catch-up
   - 指定日期 (user says YYYY-MM-DD)
2. Read the previous-Friday week's file for Fri/Sat/Sun and the target week's file for Mon..Thu (cross-year: read two files)
3. Group entries by work module; merge multi-day items. **Before writing, read `references/merging.md`** — the skill enforces a merge-into-3-to-5-buckets structure: **one table row per module** (module name in column 1, merged work items in column 2 separated by `<br>`), styled HTML tables (light-blue header `#D9E2F3`, thin grey borders `#D0D0D0`, white data rows `#FFFFFF`), no Markdown pipe tables, and no in-body dates. Column names are LLM-chosen based on what the user actually worked on that week. Do not reuse a fixed taxonomy across weeks if the work has shifted.
4. **Polish content per `references/polish-rules.md`**: rewrite raw 流水账 entries into professional SSD-test-engineer language. Use the domain glossary; light / medium / heavy polish by entry density. **Never invent facts** — keep issue / PR / version numbers verbatim; do not flip "进行中" to "已完成". **同一模块跨日的同一主题先过时间线**: 线性演进 (方案→实施→验证) 按 `references/merging.md` "状态演进写法" 写成递进句, 已被覆盖的过渡状态 (待确认/尚未改动/进行中) 不得再出现在正文或进度/风险列; 落盘前跑 `references/polish-rules.md` 自检第 5 条
5. **Build next-week plan per `references/next-week-plan.md`**: infer from current-week progress and deadlines, then **show the draft to the user and wait for confirmation** before writing to MD. Default is to show 3~7 items with P0/P1/P2 priorities. Do not write the plan to disk without the user responding.
6. Write `周报-YYYY-MM-Www.md` to `reports/YYYY-MM-Www/`. **必须**严格按下面模板, 两个 H2 小标题不可省略:

```markdown
# <span style="color:#1F4E79">周报 - 2026 第 X 周 (M/D ~ M/D)</span>

## <span style="color:#2E75B6">本周工作总结 (M/D ~ M/D)</span>

<table style="table-layout:fixed;width:100%">
  <thead>
    <tr>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;white-space:nowrap;width:10%">工作模块</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:35%">工作内容与成果</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:26%">完成进度</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:29%">风险点</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0"><span style="color:#1F4E79">工作模块名</span></td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">1. 合并后的工作内容,一句话一件事<br>2. 另一条合并后的工作内容</td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">进行中</td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">等开发定位 #412 根因</td>
    </tr>
  </tbody>
</table>

## <span style="color:#2E75B6">下周工作计划 (M/D ~ M/D)</span>

<table style="table-layout:fixed;width:100%">
  <thead>
    <tr>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;white-space:nowrap;width:10%">优先级</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:90%" colspan="3">工作计划</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0"><span style="color:#C00000">P0</span></td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0" colspan="3">推进 BIB_V1.4.3 154 转测适配,继续 bics8 兼容性测试</td>
    </tr>
  </tbody>
</table>
```

- 两个 H2 小标题 (`## 本周工作总结` / `## 下周工作计划`) **不可省略**
- **不写 "生成于 ..." 元信息行**: 标题下面直接进正文
- **正文用带样式的 HTML `<table>`** (还原 Excel: 浅蓝表头 `#D9E2F3` / 细灰边框 `#D0D0D0` / 白底数据行 `#FFFFFF`), 不用 Markdown 管道表格
- **两个表列宽对齐**: 本周表 10%/35%/26%/29%, 下周表第一列 10% + 工作计划 `colspan="3"` 占 90%
- **工作内容要有序号**: 每条内容前加 `1.` `2.` `3.`, 用 `<br>` 分隔
- **总结区数据行背景保持白色**: 不写灰底 / 蓝底 / 渐变
- **不要多余字体**: 不写 `font-family` / `font-size`, 只有表头可以 `font-weight:bold`
- 结构细节见 `references/style-spec.md`, 归并规则见 `references/merging.md`
7. Run `python scripts/check_report.py <md path>` → 校验结构 (标题齐全 / 两个 HTML 表格齐全 / 数据行白底 / 无多余字体 / 无管道表格). 报错就按提示改完再校验
8. Run `python scripts/check_report.py <md path> --plain` → 打印**去掉全部标签、表格转成可读文本的纯文本周报**, 连同报告路径一起回显, 供用户直接复制发送

## Quick workflow — edit or delete

See `references/editing.md`. Always show the original entry and require confirmation before mutating.

## Output style (.md)

纯 Markdown + 内联样式的 HTML 表格. 结构 = H1 标题 + 两个 H2 章节, 每个章节一个带样式的 `<table>` (浅蓝表头 / 细灰边框 / 白底数据行).

颜色出现在: H1/H2 标题文字, 表格第一列文字. 表格**总结区数据行背景保持白色** `#FFFFFF` — 不写灰底 / 蓝底 / 渐变, 也不写 `font-family` / `font-size` 等多余字体标记.

配色与细则见 `references/style-spec.md`. 风险没有就留空单元格 (不写"无").

**可复制发送**: 单元格内容必须是纯文本, 不要在正文里留 `<div>` / `<img>` 等标签; 需要一份不带任何标签的纯文本周报时跑 `python scripts/check_report.py <md path> --plain`, 直接复制它的输出.

## Dependencies

无第三方依赖, 只用 Python 标准库。

```bash
python3 scripts/check_report.py <md path>   # 结构校验
```

## Failure handling

- **Existing report at same path** → **必须主动问用户**: "检测到已有周报 (路径 X), 要 (1) 覆盖 (2) 备份为 .bak 后覆盖 (3) 取消?" . Never silently overwrite. 不要替用户决定。
- **重生成 ("再写一次")** → 旧版自动备份为 `.bak` 再写
- **Empty week** (no entries) → ask: "本周没记任何东西,确认要出空周报吗?" If confirmed, produce a stub with header + empty plan section.
- **Cross-year week** (e.g. W52 → W01) → read both source files; show full year in title.
- **Disk full / permission denied** → echo original input back so the user does not lose it.

## What this skill does NOT do

- No external integrations (no Feishu / Jira / Git auto-fetch)
- No scheduling, reminders, or wakeups
- Does not email anything (only generates copy-ready files)
- Does not touch anything outside the **current session root** (default `~/Documents/WeeklyNotes/`, or whatever path the user set with `用 <路径> 当根目录`)

## 用户角色与润色边界

**作者身份**: SSD 测试工程师 (固件 / 老化 / 性能 / 兼容性方向)
**读者**: 项目经理 + 上下游协作同事 (开发 / 硬件 / 产品 / QA lead)

LLM 在生成周报时**默认从 SSD 测试工程师的专业视角出发**, 但**严守禁止虚构**的红线 (issue 号 / 版本号 / 进度状态 / 协作对象 不可改写或添加)。

完整词表 / 3 档润色强度 / 红线 / 自我检查 → `references/polish-rules.md` (107 行)

## Reference index (按使用时机排序)

| 触发时机 | 必读 | 用途 |
|---|---|---|
| **新会话第一件事** | `SKILL.md` 顶部 "## 流水账文件格式" 一节 | 知道 notes 文件长啥样, 命名规则, 写周报时读哪些 |
| 每次记录 | `references/logging.md` | 解析 / 分类 / 路由日期 / 追加 / 回显 |
| "写周报" 触发 | `references/commands.md` | 哪些短语算周报触发 |
| 写本周总结前 | `references/merging.md` | **mandatory** 3-5 大类归并规则 |
| 写完 MD 前 | `references/polish-rules.md` | SSD 测试工程师润色 + **禁止虚构** 红线 |
| 写下周计划前 | `references/next-week-plan.md` | 推断 + **强制用户确认** |
| 改 / 删历史 entry | `references/editing.md` | 搜原文 / 确认 / 改 |
| 记录前分类 | `references/content-classifier.md` | A~H 8 类内容判断 |
| 调 Markdown 样式 | `references/style-spec.md` | 标题配色 / 层级 / 白底正文 / 禁止项 |
| 调脚本 / 跨平台 | `references/scripts.md` | CLI / 入参 / 输出 / 平台差异 |
