#!/usr/bin/env python3
"""smoke test: 合成一份周报 md, 跑 check_report 结构校验。

跑不通则 exit 1, 跑通则列出关键断言结果。
不依赖外部硬件, 只用标准库。

注意: 这是**测试脚本**, 不是产线代码。正常运行 skill 不需要执行它。
仅在改完 check_report.py / 样式规范后跑一次, 确认无回归。
"""
import sys
import pathlib
import tempfile
import traceback

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import importlib.util


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


chk = _load("check_report", SCRIPTS_DIR / "check_report.py")

GOOD_MD = """# <span style="color:#1F4E79">周报 - 2026 第 25 周 (6/12 ~ 6/18)</span>

## <span style="color:#2E75B6">本周工作总结 (6/12 ~ 6/18)</span>

<table style="table-layout:fixed;width:100%">
  <thead>
    <tr>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;white-space:nowrap;width:10%">工作模块</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:35%">工作内容与成果</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:26%">完成进度</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:29%">风险点</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0"><span style="color:#1F4E79">SSD 老化与回归</span></td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">1. 编写 fio 随机写 latency 脚本,支持顺序/随机/混合三种负载<br>2. 完成 3 块样品 P99 latency 回归,发现 2 个异常值,提 issue #412、#413</td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">进行中</td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">等开发定位 #412 根因</td>
    </tr>
  </tbody>
</table>

## <span style="color:#2E75B6">下周工作计划 (6/19 ~ 6/25)</span>

<table style="table-layout:fixed;width:100%">
  <thead>
    <tr>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;white-space:nowrap;width:10%">优先级</th>
      <th style="background-color:#D9E2F3;border:1px solid #D0D0D0;font-weight:bold;text-align:center;width:90%" colspan="3">工作计划</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0"><span style="color:#C00000">P0</span></td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0" colspan="3">推进 BIB_V1.4.3 154 转测适配,继续 bics8 兼容性测试</td>
    </tr>
  </tbody>
</table>
"""

PIPE_TABLE_MD = """# <span style="color:#1F4E79">周报 - 2026 第 25 周 (6/12 ~ 6/18)</span>

## <span style="color:#2E75B6">本周工作总结 (6/12 ~ 6/18)</span>

| 序号 | 工作模块 | 完成进度 |
|---|---|---|
| 1 | SSD 老化 | 进行中 |

## <span style="color:#2E75B6">下周工作计划 (6/19 ~ 6/25)</span>

- P0 计划
"""

META_LINE_MD = GOOD_MD.replace(
    '## <span style="color:#2E75B6">本周工作总结 (6/12 ~ 6/18)</span>',
    '> 生成于 2026-06-18 22:30 · 本周工作日 5 天\n\n## <span style="color:#2E75B6">本周工作总结 (6/12 ~ 6/18)</span>',
)

FONT_MD = GOOD_MD.replace(
    'font-weight:bold;text-align:center;width:35%">工作内容与成果',
    'font-size:12px;font-weight:bold;text-align:center;width:35%">工作内容与成果',
)

GREY_ROW_MD = GOOD_MD.replace(
    '<td style="background-color:#FFFFFF;border:1px solid #D0D0D0">进行中</td>',
    '<td style="background-color:#F2F2F2;border:1px solid #D0D0D0">进行中</td>',
)

COLOR_IN_BODY_MD = GOOD_MD.replace(
    '<td style="background-color:#FFFFFF;border:1px solid #D0D0D0">进行中</td>',
    '<td style="background-color:#FFFFFF;border:1px solid #D0D0D0"><span style="color:#C00000">进行中</span></td>',
)

RISK_NONE_MD = GOOD_MD.replace(
    '<td style="background-color:#FFFFFF;border:1px solid #D0D0D0">等开发定位 #412 根因</td>',
    '<td style="background-color:#FFFFFF;border:1px solid #D0D0D0">无</td>',
)

NO_NUMBER_MD = GOOD_MD.replace(
    '1. 编写 fio 随机写 latency 脚本,支持顺序/随机/混合三种负载<br>2. 完成 3 块样品',
    '编写 fio 随机写 latency 脚本,支持顺序/随机/混合三种负载<br>完成 3 块样品',
)

WIDTH_MISMATCH_MD = GOOD_MD.replace(
    'text-align:center;width:90%" colspan="3">工作计划',
    'text-align:center;width:50%" colspan="3">工作计划',
)

NO_COLSPAN_MD = GOOD_MD.replace(' colspan="3"', '')


def assert_true(cond, label):
    if not cond:
        print(f"  [FAIL] {label}")
        return False
    print(f"  [OK]   {label}")
    return True


def main():
    print("=" * 60)
    print("dml-weekly-report smoke test")
    print("=" * 60)
    passed = 0
    failed = 0

    try:
        print("\n[1] 合法 md 应通过")
        problems = chk.check(GOOD_MD)
        if assert_true(not problems, f"合法 md 无问题 (实际 {problems})"):
            passed += 1
        else:
            failed += 1

        print("\n[2] Markdown 管道表格应被拒")
        problems = chk.check(PIPE_TABLE_MD)
        if assert_true(any("管道表格" in p for p in problems), "检出 Markdown 管道表格"):
            passed += 1
        else:
            failed += 1

        print("\n[3] 生成于元信息行应被拒")
        problems = chk.check(META_LINE_MD)
        if assert_true(any("生成于" in p for p in problems), "检出生成于元信息行"):
            passed += 1
        else:
            failed += 1

        print("\n[4] font-size 应被拒")
        problems = chk.check(FONT_MD)
        if assert_true(any("font-size" in p for p in problems), "检出多余字体 font-size"):
            passed += 1
        else:
            failed += 1

        print("\n[5] 非白底数据行应被拒")
        problems = chk.check(GREY_ROW_MD)
        if assert_true(any("白底" in p for p in problems), "检出灰底数据行"):
            passed += 1
        else:
            failed += 1

        print("\n[6] 非首列着色应被拒")
        problems = chk.check(COLOR_IN_BODY_MD)
        if assert_true(any("只允许出现在第一列" in p for p in problems), "检出非首列着色"):
            passed += 1
        else:
            failed += 1

        print("\n[7] 风险点写'无'应被拒")
        problems = chk.check(RISK_NONE_MD)
        if assert_true(any("风险点留空" in p for p in problems), "检出风险点写'无'"):
            passed += 1
        else:
            failed += 1

        print("\n[8] 工作内容缺序号应被拒")
        problems = chk.check(NO_NUMBER_MD)
        if assert_true(any("缺少序号" in p for p in problems), "检出工作内容缺序号"):
            passed += 1
        else:
            failed += 1

        print("\n[9] 两表列宽不一致应被拒")
        problems = chk.check(WIDTH_MISMATCH_MD)
        if assert_true(any("宽度" in p for p in problems), "检出列宽不一致"):
            passed += 1
        else:
            failed += 1

        print("\n[10] 下周表缺 colspan 应被拒")
        problems = chk.check(NO_COLSPAN_MD)
        if assert_true(any("colspan" in p for p in problems), "检出缺 colspan"):
            passed += 1
        else:
            failed += 1

        print("\n[11] 缺 H2 应被拒")
        problems = chk.check("# 标题\n\n- 内容\n")
        if assert_true(any("H2" in p for p in problems), "检出缺失的 H2"):
            passed += 1
        else:
            failed += 1

        print("\n[12] 端到端: 写文件 + 跑 main()")
        with tempfile.TemporaryDirectory() as tmp:
            md_path = pathlib.Path(tmp) / "周报-2026-06-W25.md"
            md_path.write_text(GOOD_MD, encoding="utf-8")
            sys.argv = ["check_report.py", str(md_path)]
            if assert_true(chk.main() == 0, "check_report.main() 返回 0"):
                passed += 1
            else:
                failed += 1

        print("\n[13] --plain 转成可复制纯文本")
        plain = chk.to_plain(GOOD_MD)
        if assert_true("<span" not in plain and "<table" not in plain, "纯文本版无标签"):
            passed += 1
        else:
            failed += 1
        if assert_true("## 本周工作总结" in plain, "纯文本版保留 H2 标题文字"):
            passed += 1
        else:
            failed += 1
        if assert_true("1. 编写 fio 随机写 latency 脚本" in plain, "纯文本版保留工作内容与序号"):
            passed += 1
        else:
            failed += 1
        if assert_true("进度: 进行中" in plain and "风险: 等开发定位 #412 根因" in plain, "纯文本版拆出进度/风险"):
            passed += 1
        else:
            failed += 1
        if assert_true("P0 推进 BIB_V1.4.3 154 转测适配" in plain, "纯文本版保留计划行"):
            passed += 1
        else:
            failed += 1
    except Exception:
        print("[CRASH]")
        traceback.print_exc()
        failed += 1

    print()
    print("=" * 60)
    print(f"通过 {passed} / 失败 {failed}")
    print("=" * 60)
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
