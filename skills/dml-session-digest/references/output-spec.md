# 输出规范 (session-digest/v2)

## 为什么是 v2

v1 是给人看的日报；v2 的消费方是 **dml-weekly-report skill 的日报记录（logging）功能**。dml-weekly-report 的日常入口是流水账：`notes/YYYY-MM-Www.md` 按 `## M/D 周X` 分日期小节，小节下每条 `- HH:MM <内容>`，可选缩进子项 `  - 进度:` / `  - 风险:`；写周报时再从流水账汇总成表格。所以 v2 的规则是：**固定字段 + 固定枚举 + 跨天稳定的 ID 和模块名 + 一段可直接入账的「日报记录」区块**——周报 AI 不用重读会话、不用自己编措辞，把区块条目追加进流水账即可。

## 文件

`<root>/digests/YYYY-MM-DD.md`

## 结构

```
YAML frontmatter   ← 机器索引（日期 / 流水账文件 / 板块 / 统计）
# 会话日报 - YYYY-MM-DD (周X)
## 今日主线          ← 上下文段：目标 / 为什么 / 当前阶段 / 卡点 / 涉及工程
## 工作线总览        ← 8 列固定：背景 / 进展 / 进度 / 产出 / 风险 / 下一步
## 日报记录          ← 主要交接物：可直接追加进 dml-weekly-report 流水账的条目
## 汇总结论表        ← 证据：结论 / 依据 / 证据强度 / 影响
## 待核对与风险
## 下一步建议
## 覆盖声明
```

## frontmatter 字段

| 字段 | 必填 | 取值 / 说明 |
|---|---|---|
| `digest_schema` | 是 | `session-digest/v2` |
| `date` | 是 | `YYYY-MM-DD`，必须与 H1 一致 |
| `weekday` | 是 | 周一 ~ 周日 |
| `iso_week` | 是 | `YYYY-Www`，周报流水账文件名 `notes/YYYY-MM-Www.md` 靠它对齐 |
| `notes_file` | 是 | dml-weekly-report 流水账文件名 `YYYY-MM-Www.md`，W 周号与 `iso_week` 一致（例 `2026-12-W51.md`） |
| `notes_heading` | 是 | 流水账日期小节标题 `## M/D 周X`，M/D 不补零，与 `date`/`weekday` 一致（例 `## 12/16 周三`） |
| `mainline.id` | 是 | kebab-case，**跨天稳定**，同一目标不换 ID |
| `mainline.title` | 是 | 一句话主线标题 |
| `mainline.focus` | 否 | 当天工作重点短语 |
| `mainline.stage` | 是 | `摸底`/`方案`/`实现`/`验证`/`收尾`/`阻塞` |
| `delivery` | 是 | `none`(仅结论) / `commit` / `file` / `ticket` / `deploy` / `mixed` |
| `modules` | 是 | 列表，**跨天稳定的工作模块名**，即周报「工作模块」的取值 |
| `stats` | 是 | `sessions_total` / `sessions_in_window` / `sessions_read` / `events_body` / `events_micro` / `noise` |

## 工作线总览（8 列固定）

给 AI 理解上下文、判断进度用（也是写周报时回查的依据），真正入账的是下一节 `## 日报记录`。

| 列 | 写法 | 用途 |
|---|---|---|
| 工作线ID | kebab-case，跨天复用 | 去重、追溯 |
| 工作模块 | 与 frontmatter `modules` 一致 | 多天同类合并的 key |
| 上下文/目的 | 这件事为什么做、目标是什么（不是今天的动作） | 给 AI 背景，润色不跑偏 |
| 今日进展 | `1) …；2) …`，写"确认了什么/完成了什么"，**不写时间** | 抽成日报记录条目的素材 |
| 进度 | 见下方枚举 | 直接进日报记录 `进度:` |
| 产出 | 实物（commit SHA / 文件 / 单据号 / 部署记录）或写 `仅结论` | 判断能否写"完成/交付" |
| 风险/卡点 | 真实阻塞或依赖，没有写 `无` | 决定日报记录是否带 `风险:` 子项 |
| 下一步 | 从卡点/进度推导 | 后续计划候选 |

枚举与稳定性约束：

- `进度` 只允许：`未开始` / `进行中` / `待决策` / `受阻` / `已完成`。没有实物或验证不算 `已完成`
- `今日进展` 不写时间与日期；时间追溯交给「汇总结论表」的依据列
- 同一条主线跨天生成的日报，**工作线ID 和工作模块名保持不变**，便于对齐多天进展和核对口径
- 一个工作模块可对应多条工作线（不同 ID），但模块名要统一

## 日报记录（主要交接物）

紧跟 `## 工作线总览` 之后，放一个 ```` ```markdown ```` 围栏，围栏里只写流水账条目（不写 `## M/D 周X` 日期标题，标题由 frontmatter 的 `notes_heading` 决定）：

```markdown
- 09:17 一句话事实：做了什么 / 确认了什么 / 产出什么
  - 进度:待决策
  - 风险:真实卡点，多条用；连接
- 11:23 另一条一句话事实
  - 进度:已完成
```

写法约束：

- 每条工作线对应 1 条 `- HH:MM <内容>`；条目数与工作线总览行数一致，按时间升序
- `HH:MM` 取该工作线最早的正文事件时间（汇总结论表依据列里出现过的时间），24 小时制
- 内容是一句能独立成立的事实，保留版本号、issue 号、用例数等 ID；**不写日期和星期**（dml-weekly-report 润色规则禁止正文带日期）
- 纯文本：不写 `<br>`、HTML、markdown 管道表格、`**加粗**`、链接
- `  - 进度:` 必填，取值同工作线总览的进度枚举（未开始 / 进行中 / 待决策 / 受阻 / 已完成）
- `  - 风险:` 有真实风险/卡点才写，同一工作线多个风险用 `；` 连接；没有就整行省略，**不写 `风险:无`**（dml-weekly-report 风险规则是"没有就留空/不写无"）
- 进度和风险已写在子项里，dml-weekly-report 记完账后不必再触发它的 post-log 追问

## 汇总结论表

`序号 | 结论 | 依据（会话·时间） | 证据强度 | 影响/后续动作`

- 证据强度只允许：`已验证` / `已核实` / `待决策` / `推测`
- 周报只引用 `已验证`/`已核实`/`待决策` 的结论；`推测` 不得进周报正文
- 每条必须能追到具体会话和时间

## 与 dml-weekly-report 的交接（日报记录）

消费方是 dml-weekly-report 的 **logging（日报记录）** 功能，不是直接写周报表格。完整流程：

1. 读 digest frontmatter：`notes_file`、`notes_heading`、`date`
2. 定位 dml-weekly-report 当前会话根（会话级 `用 <路径> 当根目录` > 环境变量 `WEEKLY_NOTES_DIR` > 平台默认 `~/Documents/WeeklyNotes/`，Windows `%USERPROFILE%\Documents\WeeklyNotes\`）
3. 打开 `<root>/notes/<notes_file>`；文件不存在时按 dml-weekly-report 格式建文件头 `# YYYY 第 W 周 (M/D ~ M/D)`（ISO 周一到周日）
4. 找日期小节：已有 `## M/D 周X` → 追加到最后一个同名小节末尾；没有 → 按日期顺序新建 `notes_heading` 小节
5. 把 `## 日报记录` 围栏里的条目**原样追加**（保留 `- HH:MM` 和 `  - 进度:` / `  - 风险:` 缩进），不改写措辞、不动其他日期小节；若已有相同 `HH:MM + 内容` 的条目则跳过（防重跑重复入账）
6. 回显 `📒 已记 N 条 → <abs notes path>`；之后用户说"写周报"时，dml-weekly-report 照常从 `notes/` 汇总生成周报
7. digest 其余章节（今日主线 / 工作线总览 / 汇总结论表 / 待核对与风险 / 下一步建议）是上下文与证据，不进流水账；写周报核对口径时可回查 `digest_schema: session-digest/v2` 的历史 digest

## 完整示例（2026-12-16，真实数据）

````markdown
---
digest_schema: session-digest/v2
date: 2026-12-16
weekday: 周三
iso_week: 2026-W51
notes_file: 2026-12-W51.md
notes_heading: "## 12/16 周三"
window: "2026-12-16 00:00 ~ 24:00 +08:00"
mainline:
  id: pynvme3-migration
  title: 摸底 pynvme3 迁移到 dml_epc_auto 的可行性
  focus: 执行模型与迁移边界
  stage: 方案
delivery: none
modules:
  - 自动化框架执行链路
  - 测试工具链
stats:
  sessions_total: 41
  sessions_in_window: 6
  sessions_read: 5
  events_body: 8
  events_micro: 0
  noise: 1
---

# 会话日报 - 2026-12-16 (周三)

## 今日主线

pynvme3 套件要从 PyNVMe3 官方仓库迁移进 dml_epc_auto。今天不做编码，任务是判断可行性：摸清 pynvme3 怎么跑、auto 怎么执行、两者执行模型能否对齐、迁移要带哪些东西。当前阶段为方案待决策，唯一卡点：pynvme3 必须与盘同机进程内独占 PCIe，而 auto 是控制机经 SSH 控制测试机，二选一未定。涉及 dml_epc_pynvme3 / dml_epc_auto / dml_epc_scheduler / skills。

## 工作线总览

| 工作线ID | 工作模块 | 上下文/目的 | 今日进展 | 进度 | 产出 | 风险/卡点 | 下一步 |
|---|---|---|---|---|---|---|---|
| pynvme3-migration | 自动化框架执行链路 | 判断 pynvme3 套件能否搬进 dml_epc_auto，卡在执行模型二选一 | 1) 拆清官方骨架与 DML 自定义四层边界；2) 确认用例结束由 setup.sh reset 显式回绑驱动；3) 实跑 4458 并 0.5s 采样抓到驱动切换全生命周期；4) 归纳迁移四个核心矛盾 | 待决策 | 仅结论 | 执行模型未拍板；用例数口径 629 vs 495 不一致 | 出 1 页决策稿，选 nvme_io（18 例）做 PoC |
| auto-execution-model | 自动化框架执行链路 | 摸清目标框架怎么执行、怎么远程控盘 | 1) 梳理 conftest→TestEnv→disk fixture 流程；2) 确认 pytest 在调度机本地执行、远程只下发 SSH 命令；3) 确认同盘并存老 framework 与新 domain 两套对象模型 | 已完成 | 仅结论 | 无 | 迁移用例接入前明确走哪套对象模型 |
| ssh-remote-sftp-check | 测试工具链 | 核实「write-file 走跳板 SFTP 不支持」是否真问题 | 1) 经跳板实测 write-file/read-file/权限/校验和均通过；2) 定位旧印象来源为 v4.3 前不支持跳板的连带现象；3) 记 4 类失败现象排障对照 | 已完成 | 仅结论 | 无 | 关闭历史误判 |

## 日报记录

```markdown
- 09:17 摸底 pynvme3 迁移到 dml_epc_auto 的可行性：确认入口与运行时骨架 100% 复用官方 PyNVMe3，DML 自定义集中在初始化序列、fixture、业务封装、用例层四处；确认用例结束由 setup.sh reset 显式回绑驱动；实跑最短用例 0.43s 并用 0.5s 采样验证驱动切换全生命周期
  - 进度:待决策
  - 风险:执行模型未拍板（pynvme3 需与盘同机进程内独占 PCIe，与 auto 控制机经 SSH 控制测试机的模型冲突）；用例数口径 629 vs 495 不一致
- 11:23 核实 ssh-remote write-file/read-file 经跳板机 SFTP 均正常，定位历史「不支持跳板 SFTP」为 v4.3 之前不支持跳板的连带误判
  - 进度:已完成
- 13:52 摸清 dml_epc_auto 执行模型：pytest 在调度机本地执行、远程只分发 SSH 命令；同盘并存老 framework 与新 domain 两套对象模型
  - 进度:已完成
```

## 汇总结论表

| # | 结论 | 依据（会话·时间） | 证据强度 | 影响/后续动作 |
|---|---|---|---|---|
| 1 | pynvme3 用例必须与盘同机、进程内独占 PCIe（root + uio + 大页），与 dml_epc_auto「控制机跑 pytest + SSH 控制测试机」模型冲突 | pynvme3 迁移适配·10:44 | 已核实 | 迁移先定执行模型，否则适配无意义 |
| 2 | dml_epc_auto 的 pytest 实际跑在调度机本地，远程分发的只是 SSH 命令，代码不下发到执行机 | 调度执行与日志上报分析·14:02 | 已核实 | 迁移可保留「pytest 在控制机」的假设 |
| 3 | 入口与运行时骨架 100% 复用官方 PyNVMe3（Makefile / setup.sh / 根 conftest / pytest.ini），DML 自定义集中在初始化序列、fixture、业务封装、用例层四处 | dml Pynvme分析·09:26 | 已核实 | 迁移只带自定义四层，不动官方骨架 |
| 4 | 用例结束由 make test 在同一 shell 显式执行 setup.sh reset 完成回绑（解绑 uio → 写 new_id → bind nvme → rescan），且不掩盖 pytest 退出码 | dml Pynvme分析·09:17 | 已核实 | 迁移方案必须保留该收尾，否则设备不可用 |
| 5 | 实测最短用例 0.43s 通过，0.5s 采样完整抓到「nvme → 解绑 → uio_pci_generic → 回绑 nvme」全生命周期 | dml Pynvme分析·11:05 | 已验证 | 可作为迁移后回归的驱动观测方法 |
| 6 | 同一块盘上并存老 framework 与新 domain 两套对象模型，由 test_env fixture 负责初始化与清理 | 询问技能功能·13:52 | 已核实 | 迁移用例接入需明确走哪套 |
| 7 | write-file 经跳板机 SFTP 正常，历史「不支持」是 v4.3 前不支持跳板的连带现象 | 配置SSH跳板机·11:23 | 已验证 | 关闭历史误判，无代码改动 |

## 待核对与风险

| 事项 | 冲突/风险描述 | 建议动作 |
|---|---|---|
| 用例数口径 | 12-14 分析为 629 例（含 nvme_admin 103）；12-16 迁移分析为 495 例（未计 nvme_admin） | 估算工作量前先统一口径 |
| 执行模型未拍板 | 「pytest 在测试机本地跑」还是「控制机保留 + 新增远程执行通道」，决定后续全部适配工作 | 出决策稿后再排期 |
| 链路降速（窗口外背景，12-15 发现） | 164 上测试盘 LnkCap Gen4、实际协商 Gen3 x4 | 确认是否预期，影响性能类基线 |

## 下一步建议

- P0 出执行模型 1 页决策稿（两方案对比 + 推荐），选 1 个套件做迁移 PoC，建议从 nvme_io（18 例）起步
- P1 统一 pynvme3 用例数口径，按套件给出准确清单
- P1 把今天验证过的 0.5s 采样法沉淀为 PoC 回归的驱动绑定观测手段

## 覆盖声明

- 列表共 41 个未归档会话（nextCursor=null 已翻完），另有 1 个归档会话（最近更新 11-09，不在窗口）
- 含当日消息 6 个，排除当前会话后实读 5 个，全部成功
- 正文事件 8 条、微事件 0 条、噪音 1 条（按消息计 11%，为 1 次失败回合重试）
- 未扫描：其他设备会话；cold 会话本地投影可能不完整
- 产物核查：skills / dml_epc_pynvme3 / dml_epc_auto / dml_epc_scheduler / ReviewAgent / TestMate 今日均无新提交，remote_ssh 非 git 仓库，故定性为摸底/方案日
````

## 校验规则（check_digest.py 强制）

1. YAML frontmatter 存在且字段齐全：`digest_schema`（v2）、`date`（与 H1 一致）、`weekday`（与 `date` 的真实星期一致）、`iso_week`（按日期算对）、`notes_file`（`YYYY-MM-Www.md`，W 周号与 `iso_week` 一致）、`notes_heading`（`## M/D 周X`，月日与星期同 `date`/`weekday`）、`mainline.id/title/stage`、`delivery` 枚举、`modules` 非空、`stats` 含 `events_body`/`noise`/`sessions_read`
2. H1 形如 `# 会话日报 - YYYY-MM-DD`（周X 可选）
3. 七个 H2 齐全：今日主线 / 工作线总览 / 日报记录 / 汇总结论表 / 待核对与风险 / 下一步建议 / 覆盖声明
4. 工作线总览：8 列齐全且 ≥1 行；ID kebab-case 且唯一；进度属于五种枚举；今日进展、产出非空；工作模块与 frontmatter `modules` 一致（不一致给 WARN）
5. 汇总结论表：表头含 结论/依据/证据强度/影响（或后续）；依据非空；证据强度属于四种枚举
6. 全文不得出现明文凭据（`password=` 赋值、`root/xxx`、`xxx@123456` 形式）
7. 覆盖声明非空，且应提及正文事件/微事件/噪音计数（未提及给 WARN）
8. 日报记录：存在 ```` ```markdown ```` 围栏；条目数 == 工作线总览行数；每条 `- HH:MM <内容>` 时间合法且升序；内容非空、不写日期/星期、无 HTML/管道表格/加粗；每条恰有一个 `  - 进度:` 且取值属于进度枚举；`  - 风险:` 可有可无，但不得写 `无`
