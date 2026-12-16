# 使用指南

## 命令行接口

```bash
python scripts/read_tsd.py <file> [选项]
```

### 参数

| 参数 | 说明 |
|---|---|
| `<file>` | 目标文件路径（必填） |

### 选项

| 选项 | 说明 |
|---|---|
| `--max-bytes N` | 最多读取 N 字节（默认: 读取全部） |
| `--no-ascii` | hex dump 不显示 ASCII 栏 |
| `--summary-only` | 仅输出元信息，不输出 hex dump |
| `--entropy` | 额外计算前 4KB 数据的熵值（用于区分加密/压缩/文本） |
| `--json` | 输出机器可读的 JSON 格式 |

### 示例

```bash
# 基本用法：读取完整文件并 hex dump
python scripts/read_tsd.py test.tsd

# 仅看摘要：魔术头、大小、首尾 32 字节
python scripts/read_tsd.py test.tsd --summary-only

# 限制读取大小（处理超大文件）
python scripts/read_tsd.py large.tsd --max-bytes 4096

# 关闭 ASCII 列
python scripts/read_tsd.py test.tsd --no-ascii

# 熵分析（判断加密强度）
python scripts/read_tsd.py test.tsd --entropy

# JSON 输出（供脚本处理）
python scripts/read_tsd.py test.tsd --json
```

## 典型对话流程

### 场景 1：确认文件是否加密

用户: "帮我看一下这个 tsd 文件是不是加密的"

→ 读取文件 → 检测类型 → 报告 `tsd-encrypted` / `plaintext` / `unknown-encrypted`

### 场景 2：提取文件头部信息

用户: "这个 DUT 的测试附件里有没有什么文本内容？"

→ 读取前 1024 字节 → 检测 plaintext 则直接解码输出；检测 encrypted 则 hex dump + 熵分析

### 场景 3：批量检查目录

用户: "帮我扫一下 logs/ 目录里哪些文件是 TSD 加密的"

→ 遍历目录 → 对每个文件调用检测 → 汇总报告

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 成功 |
| 1 | 文件读取成功，但类型未知 |
| 2 | 文件不存在或不是普通文件 |
| 3 | 读取时发生错误 |
| 4 | 无效参数 |

## 依赖

- Python 3.8+
- 无第三方依赖（纯标准库）

```bash
python3 -c "import sys; print(sys.version)"  # 确认 Python 版本
```
