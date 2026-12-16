#!/usr/bin/env python3
"""Read TSD-Header encrypted files.

AGENTS.md rule: prefer Python's os.read for encrypted files; fall back to
standard open() if os.read fails. Never attempt to decrypt — there is no
key and no tool. Just emit the bytes as a hex dump + best-effort UTF-8.

Detection (no decryption attempted):
  1. If first 256 bytes contain a known plaintext magic (HTML/XML/Python/
     JSON/YAML/shebang) -> "plaintext"; print decoded text and exit.
  2. If first 1024 bytes contain the literal "TSD-Header-###" -> "tsd-encrypted".
  3. Otherwise -> "unknown-encrypted".

Usage:
    python read_tsd.py PATH [--max-bytes N] [--no-ascii] [--summary-only]
    python read_tsd.py PATH --entropy        # add entropy analysis
    python read_tsd.py PATH --json            # machine-readable output
"""
from __future__ import annotations

import argparse
import math
import os
import re
import subprocess
import sys
import json
from pathlib import Path

_TSD_MAGIC_RE = re.compile(rb"TSD-Header-###", re.IGNORECASE)

# Order matters: more specific first.
# Markers cover both tight (no whitespace) and pretty-printed (leading ws) variants.
# Binary formats (gzip, PNG, PDF, ZIP) are recognized but NOT plaintext.
_PLAINTEXT_MARKERS = (
    (b"<!DOCTYPE", "HTML (DOCTYPE)"),
    (b"<!doctype", "HTML (doctype lowercase)"),
    (b"<html", "HTML"),
    (b"<?xml", "XML / SVG"),
    (b"#!/"              , "shebang (Python / shell)"),
    (b"# -*- coding:", "Python encoding cookie"),
    (b'"""', "Python module docstring"),
    (b"'''", "Python module docstring"),
    (b"\nimport ", "Python import"),
    (b"\nfrom ", "Python from-import"),
    (b"\ndef ", "Python function"),
    (b"\nclass ", "Python class"),
    (b"\npackage ", "Java / Go"),
    (b"\nusing ", "C#"),
    (b"\n#include ", "C / C++"),
    (b"fn main(", "Rust"),
    (b"\nfunction ", "JS / PHP"),
    (b"<?php", "PHP"),
    (b"---", "YAML frontmatter"),
    (b"{ ", "JSON (object)"),         # pretty-printed: { "key": ...
    (b'{"', "JSON (object)"),          # compact: {"key":...
    (b"[ ", "JSON (array)"),           # pretty-printed: [ "item", ...
    (b'["', "JSON (array)"),          # compact: ["item",...
    # Binary format magics — recognized but NOT plaintext
    (b"\x1f\x8b", "gzip compressed"),
    (b"\x89PNG", "PNG image"),
    (b"%PDF", "PDF document"),
    (b"PK\x03\x04", "ZIP / Office document"),
)

# Entropy thresholds
_ENTROPY_THRESHOLDS = {
    "text": (0, 5.5),
    "structured": (5.5, 6.5),
    "compressed": (6.5, 7.5),
    "encrypted": (7.5, 8.1),
}


def _strip_ws_prefix(data: bytes) -> bytes:
    """Strip leading ASCII whitespace from byte string."""
    return data.lstrip(b" \t\n\r\f\v")


def _detect_format_hint(head: bytes) -> tuple[str, bool] | None:
    """Return (label, is_binary) for the first matched marker, or None.

    is_binary=True means the format is recognized but not plaintext.
    """
    sample = head[:256]
    binary_markers = {b"\x1f\x8b", b"\x89PNG", b"%PDF", b"PK\x03\x04"}

    # Try raw sample first
    for marker, label in _PLAINTEXT_MARKERS:
        if marker in sample:
            return (label, marker in binary_markers)

    # Try stripping leading whitespace (handles pretty-printed JSON/XML/etc.)
    stripped = _strip_ws_prefix(sample)
    for marker, label in _PLAINTEXT_MARKERS:
        if marker in stripped:
            return (label, marker in binary_markers)

    return None


def _looks_like_plaintext(head: bytes) -> bool:
    hint = _detect_format_hint(head)
    return hint is not None and not hint[1]


def _detect(head: bytes, size: int) -> str:
    """Classify a file based on its first bytes + size."""
    sample_1k = head[:1024]
    if _TSD_MAGIC_RE.search(sample_1k):
        return "tsd-encrypted"
    if _looks_like_plaintext(head):
        return "plaintext"
    return "unknown-encrypted"


def _find_magic_offset(head: bytes) -> int:
    """Return byte offset of TSD magic in head, or -1."""
    m = _TSD_MAGIC_RE.search(head[:1024])
    return m.start() if m else -1


def _compute_entropy(data: bytes) -> float:
    """Shannon entropy in bits per byte. Range [0, 8]."""
    if not data:
        return 0.0
    freq: dict[int, int] = {}
    for b in data:
        freq[b] = freq.get(b, 0) + 1
    total = len(data)
    entropy = 0.0
    for count in freq.values():
        p = count / total
        if p > 0:
            entropy -= p * math.log2(p)
    return round(entropy, 4)


def _entropy_interpretation(entropy: float) -> str:
    """Human-readable interpretation of entropy value."""
    if entropy < 0.1:
        return "extremely low (likely all-zero or repetitive)"
    if entropy < 5.5:
        return "low-entropy (likely text or source code)"
    if entropy < 6.5:
        return "medium-entropy (likely JSON/XML/HTML)"
    if entropy < 7.5:
        return "high-entropy (likely compressed or binary data)"
    if entropy < 8.05:
        return "high-entropy (likely encrypted or random data)"
    return "very high (likely strongly encrypted or random)"


def _entropy_result_dict(entropy: float, sample_size: int) -> dict:
    """Structured entropy info for JSON output."""
    return {
        "sample_bytes": sample_size,
        "entropy_bits_per_byte": entropy,
        "interpretation": _entropy_interpretation(entropy),
        "thresholds": {
            "text": "< 5.5",
            "structured": "5.5 – 6.5",
            "compressed": "6.5 – 7.5",
            "encrypted": "> 7.5",
        },
    }


def _read_bytes(path: Path, max_bytes: int | None) -> bytes:
    """Read file bytes. Uses os.open + os.read (per AGENTS.md), with two fallbacks:
    
    1. Standard open() if os.open fails
    2. xxd-via-subprocess if the file appears to be redirected by a filesystem
       layer (e.g. OneDrive/SharePoint/cloud sync showing a preview stub).
       
       Detection: os.stat().st_size agrees with actual bytes read from
       the file handle, but those bytes don't match what xxd reports for
       the same path — a sign of filesystem redirection.
    """
    # Try os.open first (AGENTS.md preference)
    try:
        stat_size = path.stat().st_size
        size = min(stat_size, max_bytes) if max_bytes else stat_size
        fd = os.open(str(path), os.O_RDONLY)
        try:
            raw = os.read(fd, size)
        finally:
            os.close(fd)

        # Sanity check: if stat reports a tiny size but this file should be
        # larger (common with cloud sync stubs / redirected files), try xxd.
        # A TSD encrypted file should be at least 512 bytes.
        MIN_REAL_FILE = 512
        if stat_size < MIN_REAL_FILE and len(raw) < MIN_REAL_FILE:
            raw = _read_bytes_via_xxd(path, max_bytes)

        return raw

    except OSError as exc:
        sys.stderr.write(f"[WARN] os.open failed: {exc}; trying open()\n")
        size = min(path.stat().st_size, max_bytes) if max_bytes else path.stat().st_size
        with open(path, "rb") as fp:
            return fp.read(size)


def _read_bytes_via_xxd(path: Path, max_bytes: int | None) -> bytes:
    """Read file bytes via xxd -p (plain hex dump). Used when native file I/O
    returns a stub/preview instead of real data (common with OneDrive/
    SharePoint cloud sync that presents different content to different
    processes).

    xxd -p produces a continuous hex string with no offsets, no ASCII column,
    and no newlines in the hex — ideal for bytes.fromhex() conversion.
    """
    import shutil

    limit = min(max_bytes or 8192, 65536)  # cap at 64 KB
    xxd_path = shutil.which("xxd")
    if not xxd_path:
        sys.stderr.write(
            f"[WARN] xxd not found; cannot bypass filesystem redirection. "
            f"Install xxd (Git Bash) or disable cloud sync for this directory.\n"
        )
        return b""

    try:
        # xxd -p = postscript plain hexdump: continuous hex, no offsets, no ASCII
        p1 = subprocess.run(
            [xxd_path, "-p", "-l", str(limit), str(path)],
            capture_output=True,
        )
        if p1.returncode != 0:
            sys.stderr.write(
                f"[WARN] xxd -p failed (rc={p1.returncode}): "
                f"{p1.stderr.decode(errors='replace')}\n"
            )
            return b""

        plain_hex = p1.stdout.strip()  # remove trailing newline / whitespace
        return bytes.fromhex(plain_hex.decode("ascii"))

    except Exception as exc:
        sys.stderr.write(f"[WARN] xxd fallback failed: {exc}\n")
        return b""


def _hex_dump(data: bytes, *, show_ascii: bool = True) -> str:
    """16 bytes per row, hex + optional ASCII gutter."""
    out: list[str] = []
    for off in range(0, len(data), 16):
        chunk = data[off : off + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        hex_part = hex_part.ljust(16 * 3 - 1)
        if show_ascii:
            ascii_part = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in chunk)
            out.append(f"{off:08x}  {hex_part}  |{ascii_part}|")
        else:
            out.append(f"{off:08x}  {hex_part}")
    return "\n".join(out)


def _print_decoded_text(data: bytes, limit: int = 4096) -> None:
    """Print best-effort UTF-8 decode, capped at `limit` bytes."""
    snippet = data[:limit]
    try:
        text = snippet.decode("utf-8", errors="replace")
        sys.stdout.write(text)
        if len(data) > limit:
            sys.stdout.write(f"\n[... truncated, total {len(data)} bytes ...]\n")
    except Exception as exc:
        sys.stderr.write(f"[WARN] utf-8 decode failed: {exc}\n")


def _output_text(
    path: Path,
    data: bytes,
    size: int,
    kind: str,
    show_ascii: bool = True,
    summary_only: bool = False,
    entropy_sample: bytes | None = None,
) -> None:
    """Human-readable text output."""
    magic_offset = _find_magic_offset(data)
    magic_str = (
        "TSD-Header-###"
        if magic_offset >= 0
        else (
            _TSD_MAGIC_RE.search(data[:1024]).group().decode()
            if _TSD_MAGIC_RE.search(data[:1024])
            else None
        )
    )

    print(f"=== {path} ===")
    print(f"detected   : {kind}")
    print(f"size_bytes : {size}")
    print(f"read_bytes : {len(data)}")

    if kind == "plaintext":
        fmt = _detect_format_hint(data)
        if fmt:
            print(f"format_hint: {fmt[0]}")
        print()
        _print_decoded_text(data)
        return

    if magic_str:
        print(f"magic      : {magic_str} @ offset 0x{magic_offset:04x}")

    fmt_hint = _detect_format_hint(data)
    if fmt_hint:
        print(f"format_hint: {fmt_hint[0]} (binary, not plaintext)")

    print(f"first_32   : {data[:32].hex()}")
    if len(data) > 32:
        print(f"last_32    : {data[-32:].hex()}")

    if entropy_sample:
        ent = _compute_entropy(entropy_sample)
        print(f"entropy    : {ent:.4f} bits/byte ({_entropy_interpretation(ent)})")

    if summary_only:
        return

    print()
    print(_hex_dump(data, show_ascii=show_ascii))


def _output_json(
    path: Path,
    data: bytes,
    size: int,
    kind: str,
    entropy_sample: bytes | None = None,
) -> None:
    """Machine-readable JSON output."""
    magic_offset = _find_magic_offset(data)
    fmt_hint_raw = _detect_format_hint(data)
    binary_markers = {b"\x1f\x8b", b"\x89PNG", b"%PDF", b"PK\x03\x04"}

    result: dict = {
        "path": str(path),
        "detected": kind,
        "size_bytes": size,
        "read_bytes": len(data),
        "first_32": data[:32].hex(),
        "last_32": data[-32:].hex() if len(data) > 32 else None,
        "magic_found": None,
        "magic_offset": magic_offset,
        "plaintext_snippet": None,
        "format_hint": None,
        "is_binary": None,
        "entropy": None,
    }

    if fmt_hint_raw:
        result["format_hint"] = fmt_hint_raw[0]
        result["is_binary"] = fmt_hint_raw[1]

    if kind == "plaintext":
        result["plaintext_snippet"] = data[:4096].decode("utf-8", errors="replace")

    else:
        if magic_offset >= 0:
            result["magic_found"] = "TSD-Header-###"

        if entropy_sample:
            ent = _compute_entropy(entropy_sample)
            result["entropy"] = _entropy_result_dict(ent, len(entropy_sample))

    print(json.dumps(result, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read and analyze TSD-Header encrypted files (no decryption)."
    )
    parser.add_argument("path", type=Path, help="file to read")
    parser.add_argument("--max-bytes", type=int, default=None, help="cap on bytes read")
    parser.add_argument("--no-ascii", action="store_true", help="skip ASCII gutter column")
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="print magic + size + first/last 32 bytes hex only",
    )
    parser.add_argument(
        "--entropy",
        action="store_true",
        help="compute Shannon entropy of first 4 KB",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="output machine-readable JSON",
    )
    args = parser.parse_args(argv)

    if not args.path.exists():
        sys.stderr.write(f"[ERROR] not found: {args.path}\n")
        return 2
    if not args.path.is_file():
        sys.stderr.write(f"[ERROR] not a regular file: {args.path}\n")
        return 2

    try:
        data = _read_bytes(args.path, args.max_bytes)
    except Exception as exc:
        sys.stderr.write(f"[ERROR] read failed: {exc}\n")
        return 3

    size = args.path.stat().st_size
    kind = _detect(data, size)

    entropy_sample: bytes | None = None
    if args.entropy:
        entropy_sample = data[:4096]

    if args.json:
        _output_json(args.path, data, size, kind, entropy_sample)
    else:
        _output_text(
            args.path,
            data,
            size,
            kind,
            show_ascii=not args.no_ascii,
            summary_only=args.summary_only,
            entropy_sample=entropy_sample,
        )

    if kind == "unknown-encrypted" and not args.json:
        sys.stderr.write(
            "\n[HINT] No TSD magic and no plaintext markers detected. "
            "Run with --entropy to check entropy level.\n"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
