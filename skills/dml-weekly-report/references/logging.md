# Logging workflow

## Current session root (读这节再写)

所有 read/write/回显的根 = **当前会话根**。判定顺序:

1. 用户本会话内说过 `用 <路径> 当根目录` → 用该路径 (覆盖 env)
2. 否则看 env: `WEEKLY_NOTES_DIR` 设了 → 用 env (脚本会 `expanduser` + `resolve`)
3. 否则 = 平台默认 (`~/Documents/WeeklyNotes/` 或 `%USERPROFILE%\Documents\WeeklyNotes\`)

`切回默认` 会清除第 1 项, 不清除 env; 然后按 2 → 3 顺序回退。

`notes/`, `reports/` 两个子目录都在会话根下。回显路径用 **绝对路径**,
别再用 `~/...`, 避免切过路径后用户认不出来。

如果用户切了路径后**接着发工作记录**, 静默使用新根; **不需要再问一次**。
切路径触发见 `references/commands.md` "Set / change data root"。

## On session start check (logging 流程的第一步, 整个会话只做一次)

> **什么时候做**: 收到新会话的**第一句话**时, 在走 logging 解析之前先做这个检查. 之后所有消息都跳过, 直接进下面的 ## Parse the message.

**目标**: 确认本会话的 read/write/回显去哪个根, 主动告诉用户一次, 之后别再问.

### 步骤

1. 读 `WEEKLY_NOTES_DIR` 环境变量 (LLM 用 `os.environ.get` 或 shell `echo $WEEKLY_NOTES_DIR` 探测)
2. **如果已设**:
   - 自动 `expanduser` + `resolve` 绝对化 (用 `pathlib.Path` 同 `scripts/paths.py` 逻辑)
   - 主动回显:
     ```
     📂 当前数据根 (env WEEKLY_NOTES_DIR)
       <abs-path>
       notes:   <abs>/notes
       reports: <abs>/reports
     ```
   - 记入"已确认"状态, 跳过本节, 继续走 ## Parse the message
3. **如果未设**:
   - 回显 "未检测到 env" 提示块 (完整模板见 `references/commands.md` "On session start" 一节)
   - **不要**替用户决定. 等用户回:
     - `默认` / `好` → 走平台默认, 记入已确认
     - `用 <path> 当根目录` → 切路径, 记入已确认
     - 直接发工作内容 → 视为"先用默认", **走 logging**, 但本条 echo **末尾**追加一行:
       ```
       (本周用了默认根 ~/Documents/WeeklyNotes, 要换路径说: 用 [path] 当根目录)
       ```
     - 反问 → 反问澄清

### 跨平台 env 设置模板 (给 LLM 用, 嵌入到提示块里)

- **macOS / Linux (zsh, 永久)**:
  ```bash
  echo 'export WEEKLY_NOTES_DIR=~/Documents/obsidian-notes/WeeklyNotes' >> ~/.zshrc
  source ~/.zshrc
  ```
- **macOS / Linux (bash, 永久)**:
  ```bash
  echo 'export WEEKLY_NOTES_DIR=~/Documents/obsidian-notes/WeeklyNotes' >> ~/.bashrc
  source ~/.bashrc
  ```
- **Windows PowerShell (临时)**:
  ```powershell
  $env:WEEKLY_NOTES_DIR = "C:\Users\<user>\Documents\obsidian-notes\WeeklyNotes"
  ```
- **Windows (永久, 用户级)**:
  ```powershell
  [System.Environment]::SetEnvironmentVariable(
      "WEEKLY_NOTES_DIR",
      "C:\Users\<user>\Documents\obsidian-notes\WeeklyNotes",
      "User"
  )
  # 重开 PowerShell / Codex / Claude 生效
  ```

### 不打断原则 (重要)

- 用户**第一句直接是工作内容** ("刚跟硬件组对 X") → **不要先问根**, 走 logging, echo 末尾加一行"本周用了默认根"提示
- 用户**第一句是空消息** → 走 commands.md "空消息 / 纯标点 → 拒绝", **不**做根检查
- 用户**第一句是 "写周报" / "用 X 当根目录"** → 先做根检查, 再走对应流程
- 用户**第一句是问句** ("周报怎么生成?") → 先做根检查 (env 探测 + 回显), 再回答

### 状态记录

LLM 内部维护一个会话级状态 (不持久化, 关闭会话即丢):

```
{
  "session_root": "/Users/.../WeeklyNotes",
  "source": "env" | "platform_default" | "session_override",
  "confirmed": true | false
}
```

`confirmed=true` 后, 整个会话不再做这个检查 (即使后续 env 被改).

## Parse the message

0. **剥离元前缀**: 去掉引导语, 只留工作内容本体 (例: `记录昨天工作内容：` / `今日工作：` / `补一下前天：`). 引导语里的日期词仍参与日期解析, 但不要原样写进 entry 正文
1. Split the user message into entries using these delimiters (in order):
   - 序号标记 (例: `1、` `2、` `1.` `2.` `（1）` `(1)`) — 用户显式编号时优先按编号分条
   - `。` (Chinese period) or `. ` (English period + space)
   - `；` (only when it separates two distinct work items, e.g. "…；随后转向…")
   - `\n` (explicit line break)
   - `上午` / `下午` (time-of-day markers, for diary-style entries)
2. Cap at 1..N entries; ignore empty fragments.
3. 一条消息里提到多个日期段时 (例: "昨天…今天…"), 先按日期分块, 再在块内分条, 各块记到各自日期小节

## Classify each entry

Apply the rules in `content-classifier.md`. For each entry, decide one of:
- **A. 明确非工作** — do not archive; ask the user
- **B. 模糊词** — ask the user; do not archive
- **C. 私事+工作混合** — split, archive only the work part, confirm with user
- **D. 空消息/纯标点** — reject
- **E. 重复输入** — compare against existing entries in the same date; skip or prompt
- **F. 补记历史** — route to the right date; warn if outside this week
- **G. 超长 (>500 字)** — confirm before archiving
- **H. 超短 (< 5 字)** — archive but prompt for more detail

## Resolve the target date

- No date word → today
- "今天" / "刚" / "刚才" → today
- "昨天" → today − 1
- "前天" → today − 2
- "上周X" / "上X" → resolve from named weekday
- "MM-DD" or "M月D日" → that date in the current year
- "YYYY-MM-DD" → exact date
- Ambiguous → ask

If the resolved date is more than 7 days from today, confirm before writing to a different week's file.

**补记时间戳**: 目标日期 ≠ 今天 (补记历史) 时, 条目的 `- HH:MM` 不能照抄当前时钟当成事件发生时刻:
- 用户消息里带了时间 (`上午`/`下午`/`HH:MM`) → 用该时间 (只有上午/下午时可取 `${上午=09:00 / 下午=14:00}` 并在 echo 注明)
- 没带时间 → 用**记录时刻**的 HH:MM, 并在 echo 末尾注明 `(补记，时间戳为记录时刻)`; 不要 "编" 一个更早的时刻
- 同一天补记多条时允许共用同一时间戳, 条目顺序以插入顺序为准

## Append to file

Path: `<当前会话根>/notes/YYYY-MM-Www.md` (绝对路径, 例: Obsidian 模式 `/Users/jarvs/Documents/obsidian-notes/WeeklyNotes/notes/2026-06-W25.md`)

Format inside the file:

```markdown
## 6/19 周五
- 22:06 BIB_V1.4.3 适配 154 转测,新命令自动化适配和测试
  - 进度:BIB 100%,自动化 80%
  - 风险:无
```

Atomic write: write to `YYYY-MM-Www.md.tmp` first, then `os.rename` to final. Never edit in place.

## Echo to user

```
📒 已记 N 条 → <当前会话根>/notes/YYYY-MM-Www.md
```

(实际回显用绝对路径, 例如 `📒 已记 2 条 → /Users/jarvs/Documents/obsidian-notes/WeeklyNotes/notes/2026-06-W25.md`)

If classifier flagged anything, list the flagged items separately and ask. 补记历史条目时在 echo 下补一行 `(补记 M/D，时间戳为记录时刻)`（用户给了明确时间则改写为所用时间）.

## 跨条目状态继承检查 (post-log 必做, 与 follow-up 一起)

记完新条目后, 先做一次**同主题状态排查**, 再做进度/风险追问:

1. 读同一周文件 (必要时加上上周文件尾部) 里**同一主题/模块**的已有条目, 找最近一条带 `进度:` / `风险:` 的
2. 判断新条目是否**推进或覆盖**了它 (例: `方案待确认、尚未改动文件` → `流水线建设初步完成`; `进行中` → `已完成`; `等 XX 回复` → `已回复`)
3. 如果被覆盖, **不要静默改旧条目** — 回显时指出:
   ```
   ⚠️ 12/16 那条的进度/风险已被这条推进（原：方案待确认，尚未改动文件），要同步更新旧条目吗？
   (示例: 改成「进度:已确认并进入建设」 或 回 无 跳过)
   ```
   等用户确认后按 `references/editing.md` 改旧条目 (展示原文 → 确认 → 原子写)
4. 同时提醒用户新条目是否要补 `进度:` — 新条目若自带状态词 (初步完成/待提交验证/待确认) 要写成 `进度:` 子项, 不要只埋在正文里

**为什么**: 流水账跨天记录同一主题时, 旧条目的过渡状态会过期; 若记录阶段不标记, 写周报时并列摘取就会拼出 "尚未改动文件" + "已初步完成" 这种自相矛盾的内容.

## Post-log follow-up (重要)

After every successful archive, **if the user did not mention 进度 and 风险 in the original message**, ask once:

> "刚才记的那 N 条要不要补一下进度和风险?(示例:已完成 / 进行中 / 阻塞 — 风险示例:无 / 有 1 个:XXX / 等 XX 回复。回 `无` 跳过全部)"

**Rules for the follow-up:**
- Ask **per work item**, not a generic "how's progress?" — the user should be able to copy-paste answers.
- Provide example answers to lower the cost of responding.
- Separate progress and risk into two questions.
- "回 `无`" is the explicit skip signal; honor it.
- Once the user says "别问了" / "先这样,不用问" in the current session, stop asking.
- **必问 (must ask)** when the entry contains deadline words: 明天 / 周五 / 本周 / 马上 / 周五前.
- **选问 (may ask)** for ordinary entries.
- The follow-up is **async** — the entry is already saved; the follow-up just collects metadata.

## Store the follow-up answer

Append the answer to the entry as sub-bullets:

```markdown
- 22:06 BIB_V1.4.3 适配 154 转测
  - 进度:已完成
  - 风险:无
```

When generating a report, the "进度" line takes the longest-stated progress; the "风险" line takes the risk note. If the user skipped, leave the line out entirely (not "未指定").
