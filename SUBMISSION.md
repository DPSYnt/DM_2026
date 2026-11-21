# 数据挖掘导论2026课程大作业提交说明

代码仓库：<https://github.com/DPSYnt/DM_2026>。

## 小组成员

| 姓名 | 学号 | 贡献比例 | 主要任务 |
| --- | --- | --- | --- |
| 郑海宁 | 24182605 | 1/3 | 图像聚类、图像异常检测、图像特征适配与图表分析 |
| 何润钊 | 24182617 | 1/3 | 时序预测、甲状腺检测、共形校准、指标复算与误差分析 |
| 张博一 | 24182618 | 1/3 | 财务 Agent、Ollama、训练测试和评分、仓库整理与报告统稿 |

姓名、学号和任务已从用户填写的 Word 分工表同步。每人精确占 1/3，三人合计 100%；百分比近似值为每人 33.33%。

## 正式提交文件

最终目录：`output/final-submission/数据挖掘导论2026大作业/`。

| 文件 | 内容 |
| --- | --- |
| `实验报告.pdf` | 四项必做任务、两项拓展的方法、实际结果和分析，含成员信息及仓库链接 |
| `小组分工明细表.pdf` | 姓名、学号、均分比例和具体任务 |
| `README.md` | 仓库链接、小组信息、环境与运行入口 |

正式压缩包：

```text
output/24182605_郑海宁_24182617_何润钊_24182618_张博一_数据挖掘导论2026课程大作业.zip
```

源码、完整实验结果和真实模型调用日志位于代码仓库；课程提交包按要求只包含上述三项材料。原始数据、Python 虚拟环境、模型权重、缓存和旧草稿不放入正式提交包。

## 重新生成

以下命令以项目 Python 环境为例：

```powershell
.venv\Scripts\python.exe -X utf8 build_report.py
.venv\Scripts\python.exe -X utf8 tools/finalize_contribution_form.py
.venv\Scripts\python.exe -X utf8 tools/export_contribution_pdf.py --input output/report/小组分工明细表.docx --output output/report/小组分工明细表.pdf
.venv\Scripts\python.exe -X utf8 render_report.py
.venv\Scripts\python.exe -X utf8 prepare_submission.py --final
```

分工 PDF 自动导出需要 Windows、Microsoft Word 和可选依赖 `pywin32`；也可在 Word 中手动导出。`tools/finalize_contribution_form.py` 保留用户填写的原件，生成单独的正式 Word 副本。不要用空白模板生成器覆盖已填写原件。

`prepare_submission.py --final` 核对报告、分工表中的三人姓名、学号和真实仓库链接，并阻止含“待填写”“点击填写”等占位内容的文件进入最终包。

## 课程平台

由组长上传到 <https://bhpan.buaa.edu.cn/link/AA6BCC225FF5224905A559D17A40BA163D> 的“数据挖掘导论2026大作业”文件夹。

截止时间：**2026 年 12 月 27 日 23:59（北京时间）**。

本地整理和 GitHub 推送不等于课程平台上传；请组长使用正式压缩包完成课程平台提交。
