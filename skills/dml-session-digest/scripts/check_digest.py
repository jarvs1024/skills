#!/usr/bin/env python3
"""会话日报 md 校验 (session-digest/v2)。

检查项:
- YAML frontmatter: digest_schema / date / weekday / iso_week / notes_file / notes_heading
  / mainline{id,title,stage} / delivery / modules / stats
- H1 形如 "# 会话日报 - YYYY-MM-DD", 日期与 frontmatter 一致
- 七个 H2: 今日主线 / 工作线总览 / 日报记录 / 汇总结论表 / 待核对与风险 / 下一步建议 / 覆盖声明
- 工作线总览: 8 列齐全, 行数>=1, ID 唯一且 kebab-case, 进度枚举, 今日进展/产出非空
- 日报记录: markdown 围栏条目 == 工作线行数, "- HH:MM 内容" 升序,
  进度子项必填且枚举, 风险子项不得写 无, 内容无日期/HTML/表格
- 汇总结论表: 表头含 结论/依据/证据强度/影响(或后续), 依据非空, 证据强度枚举
- 今日主线 / 覆盖声明 非空
- 明文凭据: 赋值式 / 账号@密码 -> FAIL; user/pass -> WARN

用法:
    python scripts/check_digest.py <md path>
    python scripts/check_digest.py <md path> --plain
退出码: 0 = 通过 (WARN 不影响), 1 = 有问题
"""
import re
import sys
import pathlib
from datetime import date

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

H1_RE = re.compile(r"^#\s*会话日报\s*-\s*(\d{4}-\d{2}-\d{2})")
SECTIONS = ("今日主线", "工作线总览", "日报记录", "汇总结论表", "待核对与风险", "下一步建议", "覆盖声明")
STRENGTHS = ("已验证", "已核实", "待决策", "推测")
PROGRESS = ("未开始", "进行中", "待决策", "受阻", "已完成")
STAGES = ("摸底", "方案", "实现", "验证", "收尾", "阻塞")
DELIVERIES = ("none", "commit", "file", "ticket", "deploy", "mixed")
EMPTY_CELLS = ("", "-", "—", "无", "N/A", "/")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
WEEKDAY_CHARS = "一二三四五六日"
ENTRY_RE = re.compile(r"^- (\d{1,2}):(\d{2}) (.+)$")
SUB_RE = re.compile(r"^  - (进度|风险)[:：](.+)$")
DATE_IN_TEXT_RE = re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b|\d{1,2}月\d{1,2}日|\b\d{1,2}/\d{1,2}\b")
WEEKDAY_TEXT_RE = re.compile(r"(?:周|星期)[一二三四五六日天]")

CRED_ASSIGN_RE = re.compile(
    r"(?i)(?:password|passwd|pwd|pass|secret|token|api[_-]?key|密码|口令)\s*[:=：]\s*\S+"
)
CRED_AT_RE = re.compile(r"[A-Za-z0-9._-]+@\d{4,}")
CRED_SLASH_RE = re.compile(r"(?i)\b(?:root|admin|user|test|guest|dml)/[^\s|,，]{4,}")


def split_frontmatter(lines):
    if not lines or lines[0].strip() != "---":
        return None, lines
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], lines[i + 1:]
    return None, lines


def yaml_block(fm_lines, key):
    out, inside = [], False
    for ln in fm_lines:
        if re.match(rf"^{re.escape(key)}:\s*$", ln):
            inside = True
            continue
        if inside:
            if ln and not ln.startswith((" ", "\t")):
                break
            out.append(ln)
    return out


def split_sections(lines):
    sections, current = {}, None
    for line in lines:
        m = re.match(r"^##\s+(.*)$", line)
        if m:
            current = m.group(1).strip()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return sections


def find_section(sections, keyword):
    for name, body in sections.items():
        if keyword in name:
            return name, body
    return None, None


def parse_md_table(body):
    header, rows = None, []
    for line in body:
        s = line.strip()
        if not s.startswith("|"):
            if header is not None and rows:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(c and re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if header is None:
            header = cells
        else:
            rows.append(cells)
    return header, rows


def check_frontmatter(fm_lines, h1_date):
    problems, warnings = [], []
    if fm_lines is None:
        return ["缺少 YAML frontmatter (文件应以三个连字符开头, 含 date/iso_week/mainline 等)"], warnings, []

    fm = "\n".join(fm_lines)

    if not re.search(r"^digest_schema:\s*session-digest/v2\s*$", fm, re.M):
        problems.append("frontmatter 缺少 'digest_schema: session-digest/v2'")

    m = re.search(r"^date:\s*(\d{4}-\d{2}-\d{2})\s*$", fm, re.M)
    dt, iso = None, None
    if not m:
        problems.append("frontmatter 缺少 'date: YYYY-MM-DD'")
    else:
        fm_date = m.group(1)
        if h1_date and fm_date != h1_date:
            problems.append(f"frontmatter date ({fm_date}) 与 H1 日期 ({h1_date}) 不一致")
        try:
            y, mo, d = (int(x) for x in fm_date.split("-"))
            dt = date(y, mo, d)
            iso = dt.isocalendar()
            want = f"{iso.year}-W{iso.week:02d}"
            w = re.search(r"^iso_week:\s*(\S+)\s*$", fm, re.M)
            if not w:
                problems.append("frontmatter 缺少 'iso_week: YYYY-Www'")
            elif w.group(1).strip().strip('"\'') != want:
                problems.append(f"iso_week 应为 {want}, 实际 {w.group(1)}")
        except ValueError:
            problems.append(f"frontmatter date 非法: {fm_date}")

    wd = re.search(r"^weekday:\s*(\S+)\s*$", fm, re.M)
    if not wd:
        problems.append("frontmatter 缺少 'weekday: 周X'")
    elif dt is not None:
        want_wd = "周" + WEEKDAY_CHARS[dt.weekday()]
        if wd.group(1).strip().strip('"\'') != want_wd:
            problems.append(f"weekday 应为 {want_wd} (与 date 一致), 实际 {wd.group(1)}")

    nf = re.search(r"^notes_file:\s*(\S+)\s*$", fm, re.M)
    if not nf:
        problems.append("frontmatter 缺少 'notes_file: YYYY-MM-Www.md' (dml-weekly-report 流水账文件名)")
    else:
        nf_val = nf.group(1).strip().strip('"\'')
        nm = re.fullmatch(r"(\d{4})-(\d{2})-W(\d{2})\.md", nf_val)
        if not nm:
            problems.append(f"notes_file '{nf_val}' 不符合 'YYYY-MM-Www.md'")
        elif iso is not None:
            want_wk = f"{iso.year}-W{iso.week:02d}"
            if f"{nm.group(1)}-W{nm.group(3)}" != want_wk:
                problems.append(f"notes_file '{nf_val}' 的年份/周号应为 {want_wk}.md")
            elif dt is not None and nm.group(2) != f"{dt.month:02d}":
                warnings.append(f"notes_file 月份 {nm.group(2)} 与 date 月份 {dt.month:02d} 不一致, 请确认流水账命名")

    nh = re.search(r"^notes_heading:\s*(.+?)\s*$", fm, re.M)
    if not nh:
        problems.append("frontmatter 缺少 'notes_heading: \"## M/D 周X\"' (dml-weekly-report 日期小节标题)")
    else:
        nh_val = nh.group(1).strip().strip('"\'')
        hm = re.fullmatch(r"##\s+(\d{1,2})/(\d{1,2})\s+(周[一二三四五六日])", nh_val)
        if not hm:
            problems.append(f"notes_heading '{nh_val}' 应为 '## M/D 周X' (例 ## 12/16 周三)")
        elif dt is not None:
            if hm.group(1).startswith("0") or hm.group(2).startswith("0"):
                problems.append("notes_heading 的 M/D 不补零 (示例 ## 12/6 周日, 不是 ## 12/06)")
            if int(hm.group(1)) != dt.month or int(hm.group(2)) != dt.day:
                problems.append(f"notes_heading 日期应为 {dt.month}/{dt.day} (与 date 一致), 实际 {hm.group(1)}/{hm.group(2)}")
            want_wd = "周" + WEEKDAY_CHARS[dt.weekday()]
            if hm.group(3) != want_wd:
                problems.append(f"notes_heading 星期应为 {want_wd}, 实际 {hm.group(3)}")

    mainline = "\n".join(yaml_block(fm_lines, "mainline"))
    if not mainline.strip():
        problems.append("frontmatter 缺少 mainline 块")
    else:
        if not re.search(r"^\s+id:\s*[a-z0-9]+(?:-[a-z0-9]+)*\s*$", mainline, re.M):
            problems.append("mainline 缺少 kebab-case 的 id")
        if not re.search(r"^\s+title:\s*\S+", mainline, re.M):
            problems.append("mainline 缺少 title")
        st = re.search(r"^\s+stage:\s*(\S+)\s*$", mainline, re.M)
        if not st:
            problems.append("mainline 缺少 stage")
        elif st.group(1) not in STAGES:
            problems.append(f"mainline.stage '{st.group(1)}' 不合法 (只允许 {'/'.join(STAGES)})")

    dv = re.search(r"^delivery:\s*(\S+)\s*$", fm, re.M)
    if not dv:
        problems.append("frontmatter 缺少 delivery (none|commit|file|ticket|deploy|mixed)")
    elif dv.group(1) not in DELIVERIES:
        problems.append(f"delivery '{dv.group(1)}' 不合法 (只允许 {'/'.join(DELIVERIES)})")

    modules = [ln.strip()[2:].strip() for ln in yaml_block(fm_lines, "modules") if ln.strip().startswith("- ")]
    if not modules:
        problems.append("frontmatter modules 为空 (至少列出 1 个工作模块)")

    stats = "\n".join(yaml_block(fm_lines, "stats"))
    if not stats.strip():
        problems.append("frontmatter 缺少 stats 块")
    else:
        for key in ("events_body", "noise", "sessions_read"):
            if not re.search(rf"^\s+{key}:\s*\d+", stats, re.M):
                problems.append(f"stats 缺少 '{key}' 计数")

    return problems, warnings, modules


def check_worklines(body, fm_modules):
    problems, warnings = [], []
    header, rows = parse_md_table(body)
    if header is None:
        return ["工作线总览: 找不到 markdown 表格"], warnings, 0

    cols = ("工作线ID", "工作模块", "上下文", "今日进展", "进度", "产出", "风险", "下一步")
    for key in cols:
        if not any(key in c for c in header):
            problems.append(f"工作线总览: 表头缺少 '{{{key}}}' 列")
    if not rows:
        problems.append("工作线总览: 没有数据行")

    idx = {}
    for i, c in enumerate(header):
        for key in cols:
            if key in c and key not in idx:
                idx[key] = i

    def cell(row, key):
        i = idx.get(key)
        return row[i].strip() if i is not None and i < len(row) else ""

    seen = set()
    for r, row in enumerate(rows, 1):
        wid = cell(row, "工作线ID").strip("`").strip()
        if not ID_RE.match(wid):
            problems.append(f"工作线总览第 {r} 行: 工作线ID '{wid}' 不是 kebab-case")
        elif wid in seen:
            problems.append(f"工作线总览第 {r} 行: 工作线ID '{wid}' 重复")
        seen.add(wid)

        mod = cell(row, "工作模块")
        if mod in EMPTY_CELLS:
            problems.append(f"工作线总览第 {r} 行: 工作模块为空")
        elif fm_modules and mod not in fm_modules:
            warnings.append(f"工作线总览第 {r} 行: 工作模块 '{mod}' 未列入 frontmatter modules")

        prog = cell(row, "进度").strip("`").strip()
        if prog not in PROGRESS:
            problems.append(f"工作线总览第 {r} 行: 进度 '{prog}' 不合法 (只允许 {'/'.join(PROGRESS)})")
        if cell(row, "今日进展") in EMPTY_CELLS:
            problems.append(f"工作线总览第 {r} 行: 今日进展为空")
        if cell(row, "产出") in EMPTY_CELLS:
            problems.append(f"工作线总览第 {r} 行: 产出为空 (没有实物就写 '仅结论')")

    return problems, warnings, len(rows)


def check_daily_log(body, workline_count):
    """校验 `## 日报记录` 围栏内的 dml-weekly-report 流水账条目。"""
    problems = []
    fence_start, closed, block = None, False, []
    for i, ln in enumerate(body):
        if ln.strip().startswith("```"):
            if fence_start is None:
                fence_start = i
            else:
                block = body[fence_start + 1:i]
                closed = True
                break
    if fence_start is None or not closed:
        return ["日报记录: 缺少 ```markdown 围栏 (围栏内放可直接追加到流水账的条目)"], 0

    entries = []
    cur = None
    for raw in block:
        ln = raw.rstrip()
        if not ln.strip():
            continue
        m = ENTRY_RE.match(ln)
        if m:
            hh, mm, content = int(m.group(1)), int(m.group(2)), m.group(3).strip()
            cur = {"time": (hh, mm), "content": content, "progress": [], "risk": []}
            entries.append(cur)
            n = len(entries)
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                problems.append(f"日报记录第 {n} 条: 时间 {m.group(1)}:{m.group(2)} 不合法")
            if not content:
                problems.append(f"日报记录第 {n} 条: 内容为空")
            else:
                if re.search(r"<br|</?[A-Za-z][^>]*>", content, re.I):
                    problems.append(f"日报记录第 {n} 条: 内容须为纯文本, 不要写 HTML 标签")
                if "|" in content:
                    problems.append(f"日报记录第 {n} 条: 内容不能含 '|'")
                if "**" in content:
                    problems.append(f"日报记录第 {n} 条: 内容不要用 **加粗**")
                if DATE_IN_TEXT_RE.search(content):
                    problems.append(f"日报记录第 {n} 条: 内容不要写日期 (流水账小节已有日期, 周报润色也禁止正文带日期)")
                if WEEKDAY_TEXT_RE.search(content):
                    problems.append(f"日报记录第 {n} 条: 内容不要写星期")
            continue
        sm = SUB_RE.match(ln)
        if sm and cur is not None:
            key, val = sm.group(1), sm.group(2).strip()
            if key == "进度":
                cur["progress"].append(val)
            else:
                cur["risk"].append(val)
            continue
        problems.append(f"日报记录: 无法识别的行 '{ln.strip()[:40]}' (只允许 '- HH:MM 内容' 和缩进子项 '  - 进度:' / '  - 风险:')")

    if not entries:
        problems.append("日报记录: 围栏里没有条目 (每条格式 '- HH:MM 内容')")
        return problems, 0

    if workline_count and len(entries) != workline_count:
        problems.append(f"日报记录: 条目数 ({len(entries)}) 应等于工作线总览行数 ({workline_count}), 每条工作线 1 条")

    prev = None
    for n, e in enumerate(entries, 1):
        t = e["time"]
        if prev is not None and t < prev:
            problems.append(f"日报记录第 {n} 条: 条目应按时间升序排列")
        prev = t
        if len(e["progress"]) != 1:
            problems.append(f"日报记录第 {n} 条: 必有且仅有 1 个 '  - 进度:' 子项, 实际 {len(e['progress'])} 个")
        else:
            val = e["progress"][0]
            if val not in PROGRESS:
                problems.append(f"日报记录第 {n} 条: 进度 '{val}' 不合法 (只允许 {'/'.join(PROGRESS)})")
        for rv in e["risk"]:
            if rv.strip("。. ") in ("无", "没有", "暂无"):
                problems.append(f"日报记录第 {n} 条: 没有风险就省略 '  - 风险:' 行, 不要写 '{rv}'")

    return problems, len(entries)


def check(text):
    problems, warnings = [], []
    lines = text.splitlines()
    fm_lines, body_lines = split_frontmatter(lines)

    h1_date = None
    for ln in body_lines:
        m = H1_RE.match(ln.strip())
        if m:
            h1_date = m.group(1)
            break
    if not h1_date:
        problems.append("H1 应为 '# 会话日报 - YYYY-MM-DD'")

    fm_problems, fm_warnings, fm_modules = check_frontmatter(fm_lines, h1_date)
    problems += fm_problems
    warnings += fm_warnings

    sections = split_sections(body_lines)
    for name in SECTIONS:
        if find_section(sections, name)[0] is None:
            problems.append(f"缺少章节 '## {name}'")

    _, main_body = find_section(sections, "今日主线")
    if main_body is not None:
        content = "\n".join(main_body).strip().strip("<>")
        if not content or re.fullmatch(r"[<>\s]*", content):
            problems.append("今日主线为空, 至少写一段话 (目标/为什么/阶段/卡点)")

    workline_count = 0
    _, wl_body = find_section(sections, "工作线总览")
    if wl_body is not None:
        wl_p, wl_w, workline_count = check_worklines(wl_body, fm_modules)
        problems += wl_p
        warnings += wl_w

    log_name, log_body = find_section(sections, "日报记录")
    if log_body is not None:
        log_p, _ = check_daily_log(log_body, workline_count)
        problems += log_p

    _, table_body = find_section(sections, "汇总结论表")
    header, rows = parse_md_table(table_body or [])
    if header is None:
        problems.append("汇总结论表: 找不到 markdown 表格")
    else:
        need = {"结论": False, "依据": False, "证据强度": False, "影响/后续": False}
        for c in header:
            if "结论" in c:
                need["结论"] = True
            if "依据" in c:
                need["依据"] = True
            if "证据强度" in c:
                need["证据强度"] = True
            if "影响" in c or "后续" in c:
                need["影响/后续"] = True
        for key, ok in need.items():
            if not ok:
                problems.append(f"汇总结论表: 表头缺少 '{{{key}}}' 列")
        if not rows:
            problems.append("汇总结论表: 没有数据行")

        idx = {}
        for i, c in enumerate(header):
            if "结论" in c and "结论" not in idx:
                idx["结论"] = i
            elif "依据" in c:
                idx["依据"] = i
            elif "证据强度" in c:
                idx["强度"] = i

        for r, row in enumerate(rows, 1):
            def cell(name):
                i = idx.get(name)
                return row[i].strip() if i is not None and i < len(row) else ""

            if cell("结论") in EMPTY_CELLS:
                problems.append(f"汇总结论表第 {r} 行: 结论为空")
            if cell("依据") in EMPTY_CELLS:
                problems.append(f"汇总结论表第 {r} 行: 依据为空, 每条结论都要能追到会话")
            strength = cell("强度").replace("*", "").strip()
            if strength not in STRENGTHS:
                problems.append(
                    f"汇总结论表第 {r} 行: 证据强度 '{strength}' 不合法 (只允许 {'/'.join(STRENGTHS)})"
                )

    _, cover_body = find_section(sections, "覆盖声明")
    if cover_body is not None:
        content = "\n".join(cover_body).strip().strip("<>")
        if not content or re.fullmatch(r"[<>\s]*", content):
            problems.append("覆盖声明为空, 必须写明扫描范围与跳过项")
        elif not re.search(r"噪音|过滤|微事件", content):
            warnings.append("覆盖声明未给出噪音/微事件计数, 建议写明 正文事件 X / 微事件 Y / 噪音 Z")

    for ln_no, line in enumerate(lines, 1):
        if CRED_ASSIGN_RE.search(line):
            problems.append(f"第 {ln_no} 行: 明文凭据 (password/token/密码 赋值), 请替换为 <REDACTED>")
        if CRED_AT_RE.search(line):
            problems.append(f"第 {ln_no} 行: 疑似 账号@密码 形式, 请替换为 <REDACTED>")
        elif CRED_SLASH_RE.search(line):
            m = CRED_SLASH_RE.search(line)
            warnings.append(f"第 {ln_no} 行: 形如 user/pass ({m.group(0)[:20]}), 若是凭据请脱敏; 若是路径可忽略")

    return problems, warnings


def to_plain(text):
    out = re.sub(r"</?span[^>]*>", "", text)
    out = re.sub(r"</?[A-Za-z][^>]*>", "", out)
    out = out.replace("**", "")
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}

    if not args:
        print("用法: python scripts/check_digest.py <md path> [--plain]")
        return 1
    md_path = pathlib.Path(args[0])
    if not md_path.exists():
        print(f"[ERROR] 文件不存在: {md_path}")
        return 1

    text = md_path.read_text(encoding="utf-8")
    problems, warnings = check(text)

    for w in warnings:
        print(f"[WARN] {w}")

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
