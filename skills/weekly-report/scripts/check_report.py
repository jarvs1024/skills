#!/usr/bin/env python3
"""周报 md 结构校验。

检查项:
- H1 / H2 标题齐全
- 有且只有两个带样式的 HTML 表格 (本周总结 + 下周计划)
- 表头浅蓝 #D9E2F3, 数据行白底 #FFFFFF, 边框 #D0D0D0
- 两个表列宽对齐 (第一列等宽, 下周计划的工作计划跨 3 列)
- 工作内容每条带序号
- 没有 Markdown 管道表格
- 没有 font-size / font-family 等多余字体
- 颜色只出现在标题 / 表头 / 表格第一列
- 没有 "生成于 ..." 元信息行

用法:
    python scripts/check_report.py <md path>
    python scripts/check_report.py <md path> --plain
退出码: 0 = 全部通过, 1 = 有问题
"""
import sys
import pathlib
import re

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.S | re.I)
TABLE_OPEN_RE = re.compile(r"<table\b([^>]*)>", re.I)
ROW_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
CELL_RE = re.compile(r"<t([hd])\b([^>]*)>(.*?)</t\1>", re.S | re.I)
BR_RE = re.compile(r"<br\s*/?>", re.I)
SPAN_TAG_RE = re.compile(r"</?span[^>]*>")
SPAN_COLOR_RE = re.compile(r"<span\s+style=\"[^\"]*color\s*:\s*#?[0-9A-Fa-f]{3,6}\s*\"", re.I)
PIPE_TABLE_RE = re.compile(r"^\s*\|")
FORBIDDEN_TAG_RE = re.compile(r"<(div|img|hr)\b", re.I)
FONT_STYLE_RE = re.compile(r"font-(size|family)", re.I)
FONT_WEIGHT_RE = re.compile(r"font-weight", re.I)
META_LINE_RE = re.compile(r"生成于\s*\d{4}-\d{2}-\d{2}")
NUMBER_RE = re.compile(r"^(\d+)\s*[.、)]\s*")

HEADERS = ("工作模块", "工作内容与成果", "完成进度", "风险点")
PLAN_HEADERS = ("优先级", "工作计划")

HEADER_BG = "#d9e2f3"
DATA_BG = "#ffffff"
BORDER_COLOR = "#d0d0d0"


def strip_tags(text):
    return SPAN_TAG_RE.sub("", text).strip()


def parse_tables(text):
    """返回 [{header: [(attr, text)], body: [[(attr, raw), ...]], block: str}, ...]"""
    tables = []
    for block in TABLE_RE.findall(text):
        header = []
        body = []
        for row_html in ROW_RE.findall(block):
            cells = CELL_RE.findall(row_html)
            if not cells:
                continue
            if not header and all(c[0] == "h" for c in cells):
                header = [(c[1], strip_tags(c[2])) for c in cells]
                continue
            body.append([(c[1], c[2]) for c in cells])
        m = TABLE_OPEN_RE.search(block)
        tables.append({"header": header, "body": body, "block": block, "attrs": m.group(1) if m else ""})
    return tables


def bg_of(attr):
    m = re.search(r"background(?:-color)?\s*:\s*(#[0-9A-Fa-f]{3,6})", attr, re.I)
    return m.group(1).lower() if m else None


def width_of(attr):
    m = re.search(r"width\s*:\s*(\d+(?:\.\d+)?)%", attr, re.I)
    return float(m.group(1)) if m else None


def colspan_of(attr):
    m = re.search(r"colspan\s*=\s*\"?(\d+)", attr, re.I)
    return int(m.group(1)) if m else 1


def check(text):
    problems = []
    lines = text.splitlines()

    plain_lines = [SPAN_TAG_RE.sub("", ln) for ln in lines]
    for prefix, label in [
        ("# ", "H1 报告标题"),
        ("## 本周工作总结", "H2 本周工作总结"),
        ("## 下周工作计划", "H2 下周工作计划"),
    ]:
        if not any(p.strip().startswith(prefix) for p in plain_lines):
            problems.append(f"缺少 {label} (应以 '{prefix}' 开头)")

    if META_LINE_RE.search(text):
        problems.append("出现 '生成于 ...' 元信息行, 周报标题下面直接进正文")

    tables = parse_tables(text)
    if len(tables) != 2:
        problems.append(f"应有 2 个 HTML 表格 (本周总结 + 下周计划), 实际 {len(tables)} 个")

    for idx, tbl in enumerate(tables):
        tag = "本周总结表" if idx == 0 else "下周计划表"
        header = tbl["header"]
        body = tbl["body"]
        if not header:
            problems.append(f"{tag}: 缺少表头 (<th>)")
            continue
        if not body:
            problems.append(f"{tag}: 没有数据行")
        names = [h[1] for h in header]
        expect = HEADERS if idx == 0 else PLAN_HEADERS
        for col in names:
            if col not in expect:
                problems.append(f"{tag}: 表头列名 '{col}' 不符合规范 (应为 {'/'.join(expect)})")

        for row in body:
            span_total = sum(colspan_of(attr) for attr, _ in row)
            head_span_total = sum(colspan_of(attr) for attr, _ in header)
            if span_total != head_span_total:
                problems.append(f"{tag}: 某行单元格总列数 ({span_total}) 与表头总列数 ({head_span_total}) 不一致")

    # 表格内部样式
    for idx, tbl in enumerate(tables):
        tag = "本周总结表" if idx == 0 else "下周计划表"
        attrs = tbl["attrs"]
        if "table-layout:fixed" not in attrs.lower():
            problems.append(f"{tag}: 表格缺少 table-layout:fixed, 与另一张表列宽无法对齐")
        if not re.search(r"width\s*:\s*100%", attrs, re.I):
            problems.append(f"{tag}: 表格缺少 width:100%, 与另一张表列宽无法对齐")
        for row_html in ROW_RE.findall(tbl["block"]):
            for kind, attr, inner in CELL_RE.findall(row_html):
                bg = bg_of(attr)
                if kind == "h":
                    if bg != HEADER_BG:
                        problems.append(f"{tag}: 表头背景应为 {HEADER_BG}, 实际 {bg or '未设置'}")
                else:
                    if bg != DATA_BG:
                        problems.append(f"{tag}: 数据行背景必须为白底 {DATA_BG}, 实际 {bg or '未设置'}")
                if "border" not in attr.lower():
                    problems.append(f"{tag}: 单元格缺少边框样式 (border:1px solid {BORDER_COLOR})")
                elif BORDER_COLOR not in attr.lower():
                    problems.append(f"{tag}: 边框颜色应为 {BORDER_COLOR}")
                if FONT_STYLE_RE.search(attr):
                    problems.append(f"{tag}: 出现 font-size / font-family, 不要有多余字体")
                if kind != "h" and FONT_WEIGHT_RE.search(attr):
                    problems.append(f"{tag}: font-weight 只能用在表头")

    # 颜色只允许出现在标题 / 表头 / 表格第一列
    for ln_no, ln in enumerate(lines, 1):
        stripped = ln.strip()
        if not stripped:
            continue
        if FORBIDDEN_TAG_RE.search(stripped):
            problems.append(f"第 {ln_no} 行: 出现 <div>/<img>/<hr> 等标签, 正文必须是纯文本")
        if PIPE_TABLE_RE.match(ln):
            problems.append(f"第 {ln_no} 行: 出现 Markdown 管道表格, 请用带样式的 HTML <table>")
        if FONT_STYLE_RE.search(stripped):
            problems.append(f"第 {ln_no} 行: 出现 font-size / font-family, 不要有多余字体")

    for idx, tbl in enumerate(tables):
        tag = "本周总结表" if idx == 0 else "下周计划表"
        header = tbl["header"]
        for row in tbl["body"]:
            for col_idx, (attr, raw) in enumerate(row):
                has_color = bool(SPAN_COLOR_RE.search(raw)) or bool(
                    re.search(r"(?<![-\w])color\s*:", attr, re.I)
                )
                if has_color and col_idx != 0:
                    problems.append(f"{tag}: 颜色只允许出现在第一列, 第 {col_idx + 1} 列出现着色")
                if col_idx < len(header) and "风险" in header[col_idx][1] and strip_tags(raw).strip() == "无":
                    problems.append(f"{tag}: 风险点留空即可, 不要写'无'")

    # 本周总结: 工作内容每条带序号
    if tables:
        tbl = tables[0]
        for row in tbl["body"]:
            if len(row) < 2:
                continue
            pieces = [strip_tags(p) for p in BR_RE.sub("\n", row[1][1]).split("\n")]
            pieces = [p for p in pieces if p.strip()]
            for i, piece in enumerate(pieces, 1):
                m = NUMBER_RE.match(piece)
                if not m:
                    problems.append(f"本周总结表: 工作内容第 {i} 条缺少序号 (写成 '1. xxx')")
                elif int(m.group(1)) != i:
                    problems.append(f"本周总结表: 工作内容序号不连续, 第 {i} 条应为 '{i}.'")

    # 两表列宽对齐
    if len(tables) == 2:
        sum_hdr, plan_hdr = tables[0]["header"], tables[1]["header"]
        if sum_hdr and plan_hdr:
            sum_w = [width_of(a) for a, _ in sum_hdr]
            plan_w = [width_of(a) for a, _ in plan_hdr]
            if any(w is None for w in sum_w):
                problems.append("本周总结表: 表头缺少 width, 两个表无法对齐")
            if any(w is None for w in plan_w):
                problems.append("下周计划表: 表头缺少 width, 两个表无法对齐")
            if all(w is not None for w in sum_w) and all(w is not None for w in plan_w):
                if abs(sum_w[0] - plan_w[0]) > 0.5:
                    problems.append(f"两表第一列宽度不一致 (本周 {sum_w[0]}% vs 下周 {plan_w[0]}%)")
                tail = sum(sum_w[1:])
                if abs(tail - plan_w[1]) > 1:
                    problems.append(f"下周计划表第二列宽度应为 {tail}% (与本周表后三列合计一致), 实际 {plan_w[1]}%")
            if len(plan_hdr) == 2 and colspan_of(plan_hdr[1][0]) != 3:
                problems.append("下周计划表: '工作计划'表头应写 colspan=\"3\", 才能与本周总结表对齐")
            for row in tables[1]["body"]:
                if len(row) >= 2 and colspan_of(row[1][0]) != 3:
                    problems.append("下周计划表: '工作计划'单元格应写 colspan=\"3\", 才能与本周总结表对齐")

    return problems


def table_to_text(block):
    """把一个 HTML 表格转成可读纯文本行。"""
    lines_out = []
    header = []
    body = []
    for row_html in ROW_RE.findall(block):
        cells = CELL_RE.findall(row_html)
        if not cells:
            continue
        if not header and all(c[0] == "h" for c in cells):
            header = [strip_tags(c[2]) for c in cells]
            continue
        body.append([c[2] for c in cells])
    if not body:
        return lines_out

    is_plan = header and "优先级" in header[0]
    for row in body:
        vals = [strip_tags(v).replace("\n", " ").strip() for v in row]
        if is_plan:
            lines_out.append(" ".join(v for v in vals if v))
            continue
        if vals:
            lines_out.append(vals[0])
        for col_idx, raw in enumerate(row[1:], start=1):
            hname = header[col_idx] if col_idx < len(header) else ""
            pieces = [strip_tags(p) for p in BR_RE.sub("\n", raw).split("\n")]
            pieces = [p for p in pieces if p]
            if "进度" in hname:
                if pieces:
                    lines_out.append("进度: " + " ".join(pieces))
            elif "风险" in hname:
                if pieces:
                    lines_out.append("风险: " + " ".join(pieces))
            else:
                for p in pieces:
                    lines_out.append(p if NUMBER_RE.match(p) else "- " + p)
    return lines_out


def to_plain(text):
    """去掉所有标签, 表格转成可读文本, 得到可直接复制发送的纯文本版。"""
    out = []
    pos = 0
    for m in TABLE_RE.finditer(text):
        out.append(SPAN_TAG_RE.sub("", text[pos:m.start()]))
        out.append("\n".join(table_to_text(m.group(0))))
        pos = m.end()
    out.append(SPAN_TAG_RE.sub("", text[pos:]))
    result = "\n".join(out)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}

    if not args:
        print("用法: python scripts/check_report.py <md path> [--plain]")
        return 1
    md_path = pathlib.Path(args[0])
    if not md_path.exists():
        print(f"[ERROR] 文件不存在: {md_path}")
        return 1

    text = md_path.read_text(encoding="utf-8")
    problems = check(text)

    if problems:
        print(f"[FAIL] {md_path}")
        for p in problems:
            print(f"  - {p}")
        return 1

    print(f"[OK] {md_path}")
    if "--plain" in flags:
        print()
        print(to_plain(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
