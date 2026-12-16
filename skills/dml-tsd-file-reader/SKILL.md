---
name: dml-tsd-file-reader
description: >-
  Read and analyze TSD-Header encrypted files (SSD test data / DUT attachments).
  Detects the `%TSD-Header-###%` magic header, distinguishes encrypted vs
  plaintext by sniffing the first 256 bytes for known format markers
  (HTML/XML/Python/JSON/YAML) and the first 1 KiB for the TSD magic, computes
  Shannon entropy to identify encrypted vs compressed data, and emits a hex
  dump or JSON. No decryption is attempted — there is no key and no tool.
  Use when the user asks to read, inspect, dump, analyze, check, or scan
  TSD-Header encrypted files, DUT test attachments, or any file starting
  with the magic header. Also triggers when the user mentions "TSD",
  "TSD-Header", "encrypted test data", "DUT attachment", or asks to "check
  if a file is encrypted".
---

# dml-tsd-file-reader

## What this skill does

Reads files that may be encrypted with the TSD-Header scheme (used in SSD firmware
test data / DUT attachments). It **does not decrypt** anything — there is no key
and no decryption tool available. Instead it:

1. **Detects** the file type (encrypted / plaintext / unknown)
2. **Reports** header magic, file size, entropy, and structural info
3. **Dumps** the raw bytes as hex + ASCII for manual inspection
4. **Decodes** plaintext files directly if they happen to be mislabeled

## Core decision tree

```
User asks about a file
    │
    ├── Is it a directory? → walk and check each file, summarize
    ├── Is it a glob / wildcard? → expand and process each match
    └── Single file:
            │
            ▼
        Call scripts/read_tsd.py
            │
            ├── detected = plaintext  → decode + show text
            ├── detected = tsd-encrypted → hex dump + entropy
            └── detected = unknown-encrypted → hex dump + entropy + hint
```

## CLI usage

Always prefer calling the script via Python:

```bash
python scripts/read_tsd.py <file> [options]
```

| Option | Description |
|---|---|
| `--summary-only` | Header info only, no hex dump |
| `--max-bytes N` | Cap reads at N bytes |
| `--no-ascii` | Skip ASCII column in hex dump |
| `--entropy` | Compute Shannon entropy of first 4 KB |
| `--json` | Machine-readable JSON output |

**Always use `--entropy`** when you suspect a file might be encrypted
(entropy > 7.5) vs compressed (entropy 6.5–7.5) vs text (entropy < 5.5).

## Output interpretation

Read `references/output-spec.md` for full field definitions.

### Text mode (default)

```
=== file.tsd ===
detected   : tsd-encrypted
size_bytes : 8192
read_bytes : 8192
magic      : TSD-Header-### @ offset 0x0000
first_32   : 255453442d48656164657223232325...
entropy    : 7.9831 bits/byte (high-entropy (likely encrypted or random data))

[hex dump follows...]
```

### JSON mode (`--json`)

Use `--json` when another script needs to parse the result, or when reporting
to the user in structured form.

## Detected types

| Type | Meaning | What to do |
|---|---|---|
| `plaintext` | Known format (HTML/XML/JSON/Python/...) | Decode and show text content |
| `tsd-encrypted` | TSD-Header magic found | Hex dump + entropy analysis |
| `unknown-encrypted` | No TSD magic, no plaintext markers | Hex dump + entropy + suggest `--entropy` |

## Entropy quick reference

| Entropy | Interpretation |
|---|---|
| < 5.5 | Text / source code |
| 5.5 – 6.5 | Structured data (JSON/XML/HTML) |
| 6.5 – 7.5 | Compressed (gzip/zip/PNG/JPEG) |
| > 7.5 | Encrypted or random |

Full thresholds and reasoning in `references/format.md`.

## When to call this skill

- User says: "read this TSD file", "check if this is encrypted", "dump the header"
- User says: "inspect DUT attachment", "what's in this test data file"
- User says: "scan this directory for TSD files", "find all encrypted files"
- User references a file path containing: `TSD`, `tsd`, `DUT`, `attachment`, `test_data`
- User asks: "帮我看一下这个 tsd 文件", "这个文件有没有加密", "扫描目录里哪些是加密的"

## Workflows

### Workflow 1: Read a single file

```
1. Confirm the file exists
2. python scripts/read_tsd.py <path> --entropy
3. Report findings:
   - detected type + format hint
   - file size + magic offset
   - entropy interpretation
   - first/last bytes hex
   - (no speculation about content — hex dump speaks for itself)
```

### Workflow 2: Scan a directory

```
1. Find all files: glob for *.* or user-specified pattern
2. For each file: call read_tsd.py with --summary-only --entropy
3. Group by detected type: plaintext / tsd-encrypted / unknown-encrypted
4. Report summary table
```

### Workflow 3: Check if a specific file is encrypted

```
python scripts/read_tsd.py <path> --summary-only --entropy
→ Report: type + entropy + whether TSD magic is present
```

## What this skill does NOT do

- **No decryption.** There is no key. Do not claim or imply that the encrypted
  content can be recovered.
- **No key derivation.** Do not attempt to brute-force or guess any password.
- **No modification.** This skill only reads and reports. It never writes or
  overwrites files.
- **No protocol analysis.** This skill reads files on disk, not network sockets.

## Dependencies

None — pure Python 3 standard library. No `pip install` needed.

## Reference index

| When | Read | Purpose |
|---|---|---|
| First use | `SKILL.md` (this file) | Understand detection logic |
| Understanding output fields | `references/output-spec.md` | Full JSON/text schema |
| Format details | `references/format.md` | TSD magic, entropy thresholds, header layout |
| CLI options | `references/usage.md` | Examples, exit codes, edge cases |
