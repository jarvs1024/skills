# Markdown style spec

周报只有**一个**产物: `周报-YYYY-MM-Www.md`. 目标: 还原公司风表格样式 (浅蓝表头 / 细灰边框 / 白底数据行), 两个表格列宽对齐, 简洁大气, 内容可直接复制发送.

## 层级结构

```
# 周报 - YYYY 第 X 周 (M/D ~ M/D)     ← H1, 一周一次
## 本周工作总结 (M/D ~ M/D)           ← H2, 两个, 不可省
<table> ... </table>                  ← HTML 表格, 本周总结 (4 列)
## 下周工作计划 (M/D ~ M/D)            ← H2, 第二个
<table> ... </table>                  ← HTML 表格, 下周计划 (优先级 + 工作计划 跨 3 列)
```

- **不要"生成于 ..."元信息行.** 标题下面直接进正文, 不写生成时间 / 工作日天数.
- **不写 Markdown 管道表格** (`| --- |` 那种). 用带内联样式的 **HTML `<table>`**.
- 每个 H2 章节**正好一个** `<table>`.

## 表格样式 (还原 Excel)

| 元素 | 背景 | 边框 | 字体 |
|---|---|---|---|
| 表头 `<th>` | `#D9E2F3` 浅蓝 | `1px solid #D0D0D0` | 加粗, 居中 |
| 数据行 `<td>` | `#FFFFFF` 白底 | `1px solid #D0D0D0` | 常规, 左对齐 |
| 第一列 `<td>` | `#FFFFFF` 白底 | `1px solid #D0D0D0` | 文字用 `#1F4E79` 着色 |

- **总结区 (数据行) 背景必须是白色** `#FFFFFF`, 不加灰底 / 蓝底 / 渐变
- 只允许 `background-color` / `border` / `text-align` / `font-weight` (仅表头) / `color` (仅第一列) / `width` (仅表头)
- **禁止** `font-family` / `font-size` — 不要有多余字体
- 边框统一 `#D0D0D0` 细实线, 不用粗线 / 双线 / 彩色线
- 表头居中, 数据行除第一列外都左对齐
- 表头文字**不换行** (`white-space:nowrap`), 避免"工作模 块"这种竖排

## 两表列宽对齐 (硬要求)

本周总结表和下周计划表**必须共用同一套列宽**, 上下表头边界对齐:

| 列 | 本周总结表 | 下周计划表 |
|---|---|---|
| 第 1 列 | 工作模块 — `width:10%` | 优先级 — `width:10%` |
| 第 2 列 | 工作内容与成果 — `width:35%` | 工作计划 — `colspan="3"`, `width:90%` |
| 第 3 列 | 完成进度 — `width:26%` | 被工作计划跨掉 |
| 第 4 列 | 风险点 — `width:29%` | 被工作计划跨掉 |

- **两个 `<table>` 都要写 `style="table-layout:fixed;width:100%"`** — 只有固定布局才会严格按百分比分列, 否则浏览器按内容算列宽, 两个表必然错位
- **宽度写在表头 `<th>` 上** (数据行不用写, 固定布局下按表头宽度分列)
- 下周计划表只有一行计划内容时, "工作计划"单元格用 `colspan="3"` 占满后三列, 保证左右边界与上表一致
- 百分比可微调, 但**两表必须一致**: 第一列宽度相同, 下周表第二列宽度 = 上表后三列宽度之和

## 列结构

**本周工作总结** (4 列):

| 工作模块 | 工作内容与成果 | 完成进度 | 风险点 |
|---|---|---|---|
| 阿里项目 | 1. 条目1<br>2. 条目2 | 进行中 | 待开发定位根因并闭环 |

- **工作内容与成果**: 多条内容用 `<br>` 分隔, 顺序按时间先后, **每条前面加序号** `1.` `2.` `3.`
- **完成进度**: 填该大类的整体进度, 子项差异大时取最差的; 没有就留空
- **风险点**: 没有就**留空单元格**, 不写"无"
- 大类名写在第一列, **带 `#1F4E79` 着色**

**下周工作计划** (2 列):

| 优先级 | 工作计划 |
|---|---|
| P0 | 计划内容 |

- 优先级只用 P0 / P1 / P2, 写在第一列并按级别着色 (P0 `#C00000` / P1 `#BF8F00` / P2 `#7F7F7F`)
- 工作计划是完整的一句话, 不拆子条目, **不加序号** (一条计划一行)

## 标题配色

| 位置 | 颜色 | 写法 |
|---|---|---|
| H1 周报标题 | `#1F4E79` (深蓝) | `# <span style="color:#1F4E79">周报 - 2026 第 48 周 (11/20 ~ 11/26)</span>` |
| H2 章节标题 | `#2E75B6` (蓝) | `## <span style="color:#2E75B6">本周工作总结 (11/20 ~ 11/26)</span>` |

只有这两个标题需要着色; 表格内部的颜色由表格样式控制.

## 可直接复制发送

- 表格内容写成**纯文本**, 不在 `<td>` 里塞 `<span>` / `<div>` / `<img>` (第一列的着色除外)
- `<br>` 只用于工作内容列内换行
- 需要一份**不带任何标签**的纯文本周报时, 跑 `python scripts/check_report.py <md path> --plain`, 直接复制它的输出

## 内容规则

- 风险没有就留空单元格, 不写"无"
- 进度写整体口径, 子项进度差异大时取最差的那个
- 大类内容里不带具体日期 (日期范围已经在章节标题上)
- 版本号 / issue 号 / PR 号 / 文档版本照抄, 不改写
- 每个大类 2~6 字, 用当周实际出现的工作主题命名, 沿用当周大类名不跨周照搬

## 完整示例

```markdown
# <span style="color:#1F4E79">周报 - 2026 第 48 周 (11/20 ~ 11/26)</span>

## <span style="color:#2E75B6">本周工作总结 (11/20 ~ 11/26)</span>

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
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0"><span style="color:#1F4E79">阿里项目</span></td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">1. 完成掉电测试 78 个 case 的执行收尾,累计执行进度达 100%,相关问题已全部归档<br>2. 批量更新测试环境至最新 EVT2 预测试版本,完成一轮预测试,新增 5 个固件问题并纳入跟踪</td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">进行中</td>
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0">新增问题共 9 个,待开发定位根因并闭环</td>
    </tr>
  </tbody>
</table>

## <span style="color:#2E75B6">下周工作计划 (11/27 ~ 12/3)</span>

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
      <td style="background-color:#FFFFFF;border:1px solid #D0D0D0" colspan="3">阿里项目:跟进掉电测试与 EVT2 预测试新增问题的根因定位与修复闭环</td>
    </tr>
  </tbody>
</table>
```

## 反例

| 错 | 对 |
|---|---|
| `\| 序号 \| 工作模块 \| ... \|` (Markdown 表格) | HTML `<table>` + 内联样式 |
| `> 生成于 2026-06-18 22:30 · 本周工作日 5 天` | 不写这行 |
| `<td style="background-color:#F2F2F2">` (灰底) | `<td style="background-color:#FFFFFF">` |
| `<th style="font-size:12px">` | `<th style="font-weight:bold">` |
| 工作内容 `完成 A<br>完成 B` (无序号) | 工作内容 `1. 完成 A<br>2. 完成 B` |
| 下周表只占半幅, 与上表错位 | 下周表"工作计划"用 `colspan="3"` + 同宽百分比 |
| 风险点写"无" | 风险点单元格留空 |
