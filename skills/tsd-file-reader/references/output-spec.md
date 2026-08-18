# 输出格式规范

## 文本模式（默认）

```
=== /path/to/file.tsd ===
detected   : tsd-encrypted | plaintext | unknown-encrypted
size_bytes : 8192
read_bytes : 8192
first_32   : 255453442d48656164657223232325...
last_32    : a3c8f2e1093d7b4c5d6e7f8091a2b3c4...

[hex dump follows...]
```

### 各字段说明

| 字段 | 说明 |
|---|---|
| `detected` | 检测结果枚举值（见下方） |
| `size_bytes` | 文件总大小（字节） |
| `read_bytes` | 本次读取的字节数（受 --max-bytes 影响） |
| `first_32` | 前 32 字节的十六进制字符串 |
| `last_32` | 最后 32 字节的十六进制字符串（若文件 < 32 字节则省略） |

### detected 枚举值

| 值 | 含义 | 后续处理 |
|---|---|---|
| `plaintext` | 已知格式的明文文件 | 直接解码并输出文本内容 |
| `tsd-encrypted` | 含 TSD-Header 魔术串的加密文件 | hex dump + 熵分析 |
| `unknown-encrypted` | 可能是加密或高熵二进制文件 | hex dump + 熵分析 + 建议 |

### Hex Dump 格式

```
00000000  2554 5344 2d48 6561 6465 722d 2323 2325  |%TSD-Header-###%|
00000010  2913 6602 d39a f111 8002 4c0f 3ef7 22cb  |).f.......L.>.".|
...
```

- 每行 16 字节
- 左列: 偏移量（8 位十六进制）
- 中列: 十六进制字节（每字节两位，16 字节 = 32 位 hex + 15 空格 = 47 字符）
- 右列: ASCII 可视字符（0x20–0x7E），不可见字符显示为 `.`

## JSON 模式（--json）

使用 `--json` 时输出完整结构化信息，便于脚本解析：

```json
{
  "path": "/path/to/file.tsd",
  "detected": "tsd-encrypted",
  "size_bytes": 8192,
  "read_bytes": 8192,
  "first_32": "255453442d48656164657223232325...",
  "last_32": "a3c8f2e1093d7b4c5d6e7f8091a2b3c4...",
  "entropy": {
    "sample_bytes": 4096,
    "entropy_bits_per_byte": 7.983,
    "interpretation": "high-entropy (likely encrypted or compressed)"
  },
  "plaintext_snippet": null,
  "magic_found": "TSD-Header-###",
  "magic_offset": 0
}
```

对于 plaintext 文件：

```json
{
  "path": "/path/to/file.json",
  "detected": "plaintext",
  "size_bytes": 512,
  "read_bytes": 512,
  "plaintext_snippet": "{\n  \"name\": \"test\",\n  \"version\": \"1.0\"\n}...",
  "detected_format_hint": "JSON (object)"
}
```

### JSON 字段详解

| 字段 | 类型 | 说明 |
|---|---|---|
| `path` | string | 文件绝对路径 |
| `detected` | string | 检测结果枚举 |
| `size_bytes` | int | 文件总大小 |
| `read_bytes` | int | 本次读取字节数 |
| `first_32` | string | 前 32 字节 hex |
| `last_32` | string \| null | 后 32 字节 hex |
| `entropy` | object \| null | 熵分析结果（见下方） |
| `plaintext_snippet` | string \| null | plaintext 时为解码文本（前 4KB） |
| `magic_found` | string \| null | 检测到的魔术串 |
| `magic_offset` | int | 魔术串在文件中的偏移 |

### entropy 对象

```json
{
  "sample_bytes": 4096,
  "entropy_bits_per_byte": 7.983,
  "interpretation": "high-entropy (likely encrypted or compressed)",
  "thresholds": {
    "text": "< 5.5",
    "structured": "5.5 - 6.5",
    "compressed": "6.5 - 7.5",
    "encrypted": "> 7.5"
  }
}
```

## 熵解释标准

| 熵值范围 | 解释 | 典型来源 |
|---|---|---|
| < 4.5 | 极低熵 | 全零填充 / 重复字节 |
| 4.5–5.5 | 低熵（文本） | 英文文本、代码 |
| 5.5–6.5 | 中熵（结构化） | JSON、XML、HTML |
| 6.5–7.5 | 高熵（压缩） | gzip、zip、PNG、JPEG |
| 7.5–8.0 | 极高熵（加密） | AES加密数据、随机数 |
