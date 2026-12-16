# jarvs1024/skills

个人 Codex / Claude skill 集合。每个 skill 是**自包含、跨平台、可独立安装**的模块, 用同样的目录结构同时支持两个客户端。

## 支持的客户端

| 客户端 | 触发方式 | skill 路径 | 文档 |
|---|---|---|---|
| **Codex** (桌面 / CLI) | 自动 (匹配 description 字段) | `~/.codex/skills/<name>/` | — |
| **Claude Code** (CLI) | 手动输入 `/$skill-name` | `~/.claude/skills/<name>/` | [Claude Code skills 文档](https://docs.claude.com/en/docs/claude-code/skills) |

两个客户端的 skill 文件结构**完全一致** (`SKILL.md` + `references/` + `scripts/` + `agents/openai.yaml`), 本仓库直接装两份即可。

## 目录

- [安装](#安装)
- [可用 skill 列表](#可用-skill-列表)
- [使用 skill](#使用-skill)
- [数据目录与覆盖方式 dml-weekly-report](#数据目录与覆盖方式-dml-weekly-report)
- [添加新 skill](#添加新-skill)
- [升级](#升级)
- [仓库布局](#仓库布局)
- [依赖](#依赖)
- [许可](#许可)

## 安装

下载 zip → 解压 → 拷到目标目录 → 装依赖 → 验证。

**适用于所有客户端** (Codex / Claude Code / 任何支持 skills 的 agent):

```bash
# 1. 下载 zip
curl -L -o /tmp/skills.zip https://github.com/jarvs1024/skills/archive/refs/heads/main.zip

# 2. 解压, 得到 skills-main/skills/{dml-weekly-report,dml-ssh-remote}/
unzip /tmp/skills.zip -d /tmp/

# 3. 拷到目标目录 (任选 / 全选, 拷到哪个就用哪个客户端)
mkdir -p ~/.codex/skills ~/.claude/skills ~/.agents/skills
for s in dml-weekly-report dml-ssh-remote; do
  cp -R /tmp/skills-main/skills/$s ~/.codex/skills/$s
  cp -R /tmp/skills-main/skills/$s ~/.claude/skills/$s
  cp -R /tmp/skills-main/skills/$s ~/.agents/skills/$s
done

# 4. 装依赖 (dml-weekly-report -> openpyxl; dml-ssh-remote -> paramiko)
pip3 install --user openpyxl paramiko

# 5. 验证
python3 ~/.codex/skills/dml-weekly-report/scripts/smoke_test.py
# 期望: 通过 13 / 失败 0
python3 -m pytest ~/.codex/skills/dml-ssh-remote/scripts -v
# 期望: 37 passed
```

**Windows PowerShell**:

```powershell
# 1. 下载 zip
Invoke-WebRequest -Uri "https://github.com/jarvs1024/skills/archive/refs/heads/main.zip" -OutFile "$env:TEMP\skills.zip"

# 2. 解压
Expand-Archive -Path "$env:TEMP\skills.zip" -DestinationPath "$env:TEMP\"

# 3. 拷到目标目录 (任选)
foreach ($s in @('dml-weekly-report','dml-ssh-remote')) {
  $src = Join-Path $env:TEMP "skills-main\skills\$s"
  Copy-Item -Recurse $src "$env:USERPROFILE\.codex\skills\$s"
  Copy-Item -Recurse $src "$env:USERPROFILE\.claude\skills\$s"
  Copy-Item -Recurse $src "$env:USERPROFILE\.agents\skills\$s"
}

# 4. 装依赖
pip install openpyxl paramiko

# 5. 验证
python $env:USERPROFILE\.codex\skills\dml-weekly-report\scripts\smoke_test.py
python -m pytest $env:USERPROFILE\.codex\skills\dml-ssh-remote\scripts -v
```

**完成后**:

- **Codex**: 重启 Codex app / 新开 thread, 新会话里 "Available skills" 会出现 dml-weekly-report 和 dml-ssh-remote, 自动匹配触发
- **Claude Code**: 重启 / 新开会话, 输入 `/dml-weekly-report` 或 `/dml-ssh-remote` 触发
- **其它 agent**: 启动时按各自约定加载 `~/.codex/skills/` 或 `~/.claude/skills/` 或 `~/.agents/skills/`

## 可用 skill 列表

| Skill | 简介 | 主要场景 |
|---|---|---|
| [**dml-weekly-report**](skills/dml-weekly-report/) | 周报生成 + 工作流水账, 输出公司风 .xlsx | 每天随手记工作 / 周四一键出周报 / 修改历史记录 |
| [**dml-ssh-remote**](skills/dml-ssh-remote/) | SSH 远程主机管理: 配置/连接/上传/下载/网络探测 | 在测试服务器执行命令、上传压测包、批量跑脚本、按环境配置只读/时间窗口约束 |

> 后续会持续添加新 skill, 上表会同步更新。

---


## 使用 skill

装好后, **新开客户端会话** 就能用。

### dml-weekly-report 使用示例

| 你说 (Codex 自动触发) | 你输入 (Claude 手动) | 行为 |
|---|---|---|
| "记一笔" / "刚才跟 X 开了个会" | `/dml-weekly-report` + "记一笔 ..." | 追加到本周流水账 |
| "写周报" / "出周报" | `/dml-weekly-report` + "写周报" | 反问日期 → 读流水账 → 出 .xlsx |
| "把昨天那条 X 改成 Y" | `/dml-weekly-report` + "改 ..." | 改历史记录 |
| "刚才那条删掉" | `/dml-weekly-report` + "删 ..." | 删本周最后一条 |
| "再写一次" | `/dml-weekly-report` + "再写一次" | 重生成, 旧版备份为 .bak |

详细规则看 [dml-weekly-report/SKILL.md](skills/dml-weekly-report/SKILL.md)。

### dml-ssh-remote 使用示例

| 你说 (Codex 自动触发) | 你输入 (Claude 手动) | 行为 |
|---|---|---|
| "连到 lab-nvme-01" / "ssh lab-nvme-01" | `/dml-ssh-remote` + "连到 lab-nvme-01" | 连一次 SSH, 打印 host key + uname |
| "在 lab-nvme-01 上跑 uname -a" | `/dml-ssh-remote` + "在 lab-nvme-01 上跑 uname -a" | 远端 exec 单条命令 |
| "把 D:\pkg 传到 lab-nvme-01 的 /tmp/" | `/dml-ssh-remote` + "把 ... 传到 ..." | SFTP 上传 (自动 mkdir -p) |
| "从 lab-nvme-01 拉 /var/log/messages" | `/dml-ssh-remote` + "从 ... 拉 ..." | SFTP 下载 |
| "查 lab-nvme-01 网络" | `/dml-ssh-remote` + "查 ... 网络" | probe-net, 默认探 github/baidu/pypi |
| "添加主机 lab-nvme-02, IP 192.168.10.22, 用户 tester" | `/dml-ssh-remote` + "添加主机 ..." | session add 写入配置 |
| "列出主机" / "导出配置" | `/dml-ssh-remote` + "列出主机" / "导出配置" | session list / config show (密码遮罩) |

详细参数、退出码、风险模式看 [dml-ssh-remote/SKILL.md](skills/dml-ssh-remote/SKILL.md) 和 [cli-reference.md](skills/dml-ssh-remote/references/cli-reference.md)。

### 配置与凭据：dml-ssh-remote

配置文件按以下优先级解析：

1. `$SSHR_CONFIG_DIR/ssh_remote_config.json`
2. `$XDG_CONFIG_HOME/ssh_remote_config.json`
3. `~/.config/ssh_remote_config.json` (Windows: `%USERPROFILE%\.config\ssh_remote_config.json`)

**密码以明文存储在该 JSON 文件里**：

- POSIX: 启动时会校验文件权限, 若过宽会打印警告. 务必保持 `0600`.
- Windows: 建议把目录加入 EFS 或限制 ACL. 切勿提交到 Git.

约束机制 (defaults < environment < host, 后者覆盖前者):

| 字段 | 作用 |
| --- | --- |
| `read_only` | 禁止 exec/upload, 但 test/download/probe-net 仍可用 |
| `allowed_hours` | 本地时间窗口 (如 `"09:00-18:00"`), 窗外拒绝 exec/upload |
| `network_isolated` | 内网隔离; exec/upload 命中公网特征 (curl/wget/yum/apt/pip install/...) 直接拒绝 |
| `denied_patterns` | 正则列表, 命令匹配任一即拒绝 (退出码 18) |
| `require_double_confirm` | 每次 exec 都需一次性 RUN-XXXXXX token |

测试服务器通常在内网隔离, 推荐第一次连上时先 `probe-net`, 然后按 [offline-workflow.md](skills/dml-ssh-remote/references/offline-workflow.md) 走 "本地下载 → 上传 → 远端安装" 套路。

### 数据目录与覆盖方式 dml-weekly-report

`dml-weekly-report` 默认把数据放在平台默认目录:

- **macOS / Linux**: `~/Documents/WeeklyNotes/`
- **Windows**: `%USERPROFILE%\Documents\WeeklyNotes\` (即 `C:\Users\<用户>\Documents\WeeklyNotes\`)

布局:

```
<root>/
├── notes/YYYY-MM-Www.md          # 流水账
└── reports/YYYY-MM-Www/
    ├── 周报-YYYY-MM-Www.md
    └── 周报-YYYY-MM-Www.xlsx     # 主输出
```

有**三种方式**改变根目录, 优先级从高到低:

#### 1. 会话级覆盖 (推荐, 临时切到任意路径)

在 Codex / Claude 会话里直接说:

- `用 <路径> 当根目录` → 后续所有 read/write/回显都走该路径
- `用回默认` / `切回默认` → 清除会话级, 回到 env (若有) 或平台默认
- `当前根目录在哪?` → 回显当前生效的根 + 来源

支持任意绝对或相对路径, `~` 自动展开, 不存在会反问是否创建。

**示例 — Obsidian vault**:

> 你: 用 ~/Documents/obsidian-notes/WeeklyNotes 当根目录
>
> LLM: ✅ 已切换根目录: /Users/jarvs/Documents/obsidian-notes/WeeklyNotes
>         notes:   /Users/jarvs/Documents/obsidian-notes/WeeklyNotes/notes
>         reports: /Users/jarvs/Documents/obsidian-notes/WeeklyNotes/reports
>       本会话所有读/写/回显都走这里。说 "切回默认" 还原。
>
> 你: 刚跟硬件组对 FW trim 状态机
>
> LLM: 📒 已记 1 条 → /Users/jarvs/Documents/obsidian-notes/WeeklyNotes/notes/2026-06-W25.md

会话级覆盖**不影响脚本默认值**, 不持久化, 重启会话后自动回到下一优先级 (env / 平台默认)。

#### 2. 环境变量 `WEEKLY_NOTES_DIR` (整个 shell 进程级)

适合"这个项目长期用某个根"。

**macOS / Linux** (临时):

```bash
export WEEKLY_NOTES_DIR=~/Documents/obsidian-notes/WeeklyNotes
# 启动 Codex / Claude, 之后的 read/write 走 obsidian-notes
```

**macOS / Linux** (永久, 写到 `~/.zshrc` 或 `~/.bashrc`):

```bash
echo 'export WEEKLY_NOTES_DIR=~/Documents/obsidian-notes/WeeklyNotes' >> ~/.zshrc
source ~/.zshrc
```

**Windows PowerShell** (临时, 仅当前 shell):

```powershell
$env:WEEKLY_NOTES_DIR = "C:\Users\<用户>\Documents\obsidian-notes\WeeklyNotes"
```

**Windows** (永久, 用户级):

```powershell
[System.Environment]::SetEnvironmentVariable(
    "WEEKLY_NOTES_DIR",
    "C:\Users\<用户>\Documents\obsidian-notes\WeeklyNotes",
    "User"
)
# 重开 PowerShell / Codex 生效
```

`scripts/paths.py` 启动时直接读 `WEEKLY_NOTES_DIR`, 命中后 `expanduser` + `resolve` 绝对化。

#### 3. 改 `paths.py` 默认值 — 不推荐

会影响所有用户和机器。除非你 fork 了 skill 不打算共享, 否则别用这个。

#### 覆盖优先级汇总

| 会话级 | env | 实际根 |
|---|---|---|
| 未切 | 未设 | 平台默认 `~/Documents/WeeklyNotes` |
| 未切 | `~/A/B` | `~/A/B` (env 兜底) |
| `用 ~/C/D 当根目录` | 未设 | `~/C/D` (会话级) |
| `用 ~/C/D 当根目录` | `~/A/B` | `~/C/D` (会话级胜出, env 被遮蔽) |
| 任意 | 任意 | "切回默认" → 清会话级, 回 env (若有) → 否则平台默认 |

### 同时装 Codex + Claude

两个客户端用同一份 skill, 互不干扰。数据目录 `~/Documents/WeeklyNotes/` 是**共享的**, 两边写的流水账和周报互相可见。

## 添加新 skill

每个 skill 是 `skills/<skill-name>/` 一个子目录, 自带 `SKILL.md` + `references/` + `scripts/` + `agents/openai.yaml`, 符合 Codex / Claude 通用规范。

新加 skill 的步骤:

1. 在 `skills/` 下建子目录 (例: `skills/my-new-skill/`)
2. 按规范写 `SKILL.md` (YAML frontmatter + markdown body)
3. 可选: `references/`, `scripts/`, `agents/openai.yaml`
4. 跑 `python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/my-new-skill` 验证
5. commit + push 到 main 分支
6. 在本 README 的"可用 skill 列表"加一行

参考 [dml-weekly-report](skills/dml-weekly-report/) 看完整结构。


## 升级

重新执行 [安装](#安装) 步骤 1-3 (覆盖即可). 装新 skill 同理.

> **开发者 (可选)**: 想 `git pull` 升级可以这样:
> ```bash
> cd <目标 skill 目录>     # 例: ~/.claude/skills/dml-weekly-report
> git init -b main
> git remote add origin https://github.com/jarvs1024/skills.git
> git pull origin main --rebase
> ```
> 之后 `git pull` 即可. 但 zip 装更简单, 不推荐用 git 除非你要本地改 skill.

## 仓库布局

```
.
├── README.md                       # 本文件
├── .gitignore                      # 排除 __pycache__/ 等
└── skills/
    ├── dml-weekly-report/              # dml-weekly-report skill (Codex + Claude 通用)
    │   ├── SKILL.md
    │   ├── agents/openai.yaml
    │   ├── references/
    │   └── scripts/
    └── dml-ssh-remote/                 # dml-ssh-remote skill (Codex + Claude 通用)
        ├── SKILL.md
        ├── agents/openai.yaml
        ├── references/
        │   ├── cli-reference.md
        │   ├── offline-workflow.md
        │   └── troubleshooting.md
        └── scripts/
            ├── ssh_ops.py          # 主入口: test / exec / upload / download / probe-net / session / config
            └── test_*.py           # 37 个 pytest 用例 (路径/约束/配置三类)
```

## 依赖

| Skill | Python 包 | 命令 |
|---|---|---|
| dml-weekly-report | `openpyxl` | `pip3 install --user openpyxl` |
| dml-ssh-remote | `paramiko` (含传递依赖 `cryptography`) | `pip3 install --user paramiko` |

## 许可

仅个人使用, 不对外授权。
