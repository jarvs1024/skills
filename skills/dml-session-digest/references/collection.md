# 采集：会话发现与读取

## 工具与参数

| 步骤 | 工具 | 关键参数 |
|---|---|---|
| 列会话 | `mcp__builtin__list_chat_sessions` | `limit` 1..50（默认 20）；翻页用上次返回的 `nextCursor`；已归档会话必须 `archived: true` 单独列 |
| 读会话 | `mcp__builtin__read_chat_session` | `sessionId` + `sessionRef`（两个字段都要）；`turnLimit` 1..20（默认 5）；`maxOutputCharsPerItem` 200..8000；`includeToolOutputs` 默认 false |

`list_chat_sessions` 返回的关键字段：

- `sessionId` / `sessionRef`（含 `authorityEndpointId`，回读时原样传）
- `cwd` = 工程归属，直接用于"跨工程"统计
- `title`、`updatedAt`（**epoch 毫秒**）、`runtimeState`、`archived`

`read_chat_session` 返回的消息字段：

- `role`：user / assistant / system（`hook-activity:*` 是钩子活动，**没有正文，直接忽略**）
- `timestamp`：ISO8601 **UTC**（`...Z`）
- `status`：`completed` / `failed`（failed 的助手回合 = 该轮没出结论，可作为"重试/受阻"信号）
- `text`、`tools`

## 窗口过滤（三步，别省）

1. `updatedAt < 窗口起点` → **肯定没有**窗口内消息，直接跳过（updatedAt 只会因新消息前进）
2. `updatedAt >= 窗口起点` → 候选，但**不代表**有窗口内消息，必须回读
3. 回读后逐条判 `timestamp`：UTC → 本地（东八区 +8h）→ 落在窗口内才保留

> 反例：会话 12-14 开始、今天又追加了一轮，`updatedAt` 是今天，但大部分消息是前天的。按 updatedAt 归日会把两天的工作混在一起。

## token 控制

- 起步 `turnLimit=6` + `maxOutputCharsPerItem=1500`：足够读出每个会话的意图与结论
- 当日消息不够（比如只是打个卡）→ 提到 8/12
- `turnLimit` 上限 20；超出部分用 `hasMoreBefore` 判断是否需要更大窗口
- **不要**因为好奇把 `includeToolOutputs=true` 打开：工具输出体积大且几乎不提供结论。只有需要核实"到底执行了什么命令/改了什么文件"时才开，且 `maxOutputCharsPerItem` 压到 800
- 助手消息被截断（末尾 `…`）时，先尝试提高 `maxOutputCharsPerItem` 到 3000 单读一条，仍截断就按"结论已足够"处理，不要为读全而无限拉高

## 读取局限（必须写进「覆盖声明」）

1. **隐藏的协作执行会话**默认不可见，目录里不会出现
2. **已归档会话**需要 `archived: true` 再列一次；只查默认列表会漏
3. **其他设备/远端会话**不在本机目录，扫不到
4. **cold 会话**的本地投影可能为空或只覆盖最近一段，`hasMoreBefore` 真也只代表本地副本内还有；历史可能不完整
5. **读取失败**（authority 离线等）要在声明里点名，不能当作"没有会话"

## 常见坑

- `sessionRef` 不能自己拼，`authorityEndpointId` 必须用列表里发回来的值
- 当前会话自身要显式排除，否则日报里会出现"正在写日报"这种自指条目
- `hook-activity` 消息计数会让"消息条数"虚高，统计时排除 system 角色
- 同一会话可能先有一轮 `failed` 助手回合、紧接用户重问：这是"受阻后重试"，可作为风险信号，但结论只取成功那轮
- **标题不可信**：过滤判定必须发生在读正文之后，规则见 `noise-filter.md`
