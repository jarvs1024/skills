# Scripts reference

所有脚本跨 Windows / macOS / Linux, 路径用 `pathlib`, 输出强制 UTF-8。Windows 终端会自动 `reconfigure` 到 UTF-8 避免中文 print 报错。

**只依赖 Python 标准库**, 不需要装任何第三方包。

## scripts/paths.py

跨平台数据目录解析。

```python
from paths import data_root, notes_dir, reports_dir, ensure_dirs
root = ensure_dirs()  # 不存在会自动建 (notes/ + reports/)
```

优先级: `WEEKLY_NOTES_DIR` 环境变量 > 系统默认 (`~/Documents/WeeklyNotes/` 或 `%USERPROFILE%\Documents\WeeklyNotes\`)。

## scripts/check_report.py

校验一份周报 md 的结构是否符合 `references/style-spec.md`。

Usage:
```bash
python3 scripts/check_report.py <path-to-md>            # 只校验
python3 scripts/check_report.py <path-to-md> --plain    # 校验 + 打印可复制发送的纯文本版
```

检查项:
- H1 报告标题 / H2 `本周工作总结` / H2 `下周工作计划` 齐全
- 有且只有两个带样式的 HTML `<table>` (本周总结 4 列 / 下周计划 2 列), 每行列数与表头一致
- 表头背景 `#D9E2F3`、数据行背景 `#FFFFFF` (白底)、边框 `#D0D0D0`
- **两表列宽对齐**: 第一列等宽, 下周计划"工作计划"列宽 = 本周表后三列合计, 且带 `colspan="3"`
- **工作内容每条带序号** (`1.` `2.` `3.`, 每个大类内从 1 重新开始)
- 没有 Markdown 管道表格
- 没有 `font-size` / `font-family`; `font-weight` 只允许出现在表头
- 颜色只出现在标题 / 表头 / 表格第一列
- 没有 `生成于 ...` 元信息行
- 风险点单元格不写 "无"

`--plain` 会额外输出一份**去掉全部标签、表格转成列表文本**的纯文本周报, 用户可直接复制发送。

退出码: 0 = 全部通过, 1 = 有问题 (逐条打印问题位置)。

## Adding new scripts

When you find yourself rewriting the same Python snippet for a second time, promote it into `scripts/` so the next invocation does not pay that cost.

## scripts/smoke_test.py

回归测试 (只用标准库)。合成几份 md (合法的 / 带管道表格的 / 带生成于元信息行的 / 带 font-size 的 / 灰底数据行的 / 非首列着色的 / 风险点写"无"的 / 工作内容缺序号的 / 两表列宽不一致的 / 下周表缺 colspan 的 / 缺标题的), 断言 `check_report` 能正确放行和拦截。

跑法:
```bash
python3 scripts/smoke_test.py
# 或 Windows
python scripts\\smoke_test.py
```

退出码: 0 = 全部通过, 1 = 有失败。建议在改完 `check_report.py` 或样式规范后跑一次。
