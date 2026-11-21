# 数据挖掘导论 2026 课程大作业

本项目依据本目录《作业说明_2026.pdf》完成四项必做实验和两项拓展的实现。
所有实验结果均由代码实际运行生成。企业财务问答已使用本地 Ollama 完成基础版和改进版各 37 道训练题、19 道测试题与完整独立进程评分。112 条记录中包含 110 条模型回答和 2 条明确拒答，评分 API 失败为 0。完整对照入口为 `run_finance_benchmark.py`，结果清单与汇总保存于 `output/financeqa/`。

**代码仓库链接：[https://github.com/DPSYnt/DM_2026](https://github.com/DPSYnt/DM_2026)。**

提交清单与仓库上传步骤见 [SUBMISSION.md](SUBMISSION.md)。小组成员为郑海宁（24182605）、何润钊（24182617）、张博一（24182618），三人贡献比例均为 1/3，合计 100%。用户填写的分工原件保存在 `output/report/小组分工明细表_三人均分_可填写.docx`，正式 PDF 为 `output/report/小组分工明细表.pdf`。

## 数据与目录

保留原始数据文件不变。忽略所有 `__MACOSX` 资源分叉文件。
原始数据准备方式与课程下载链接见 [DATA.md](DATA.md)；源码仓库不包含原始数据、模型权重或虚拟环境。

```text
Cluster/Cluster/dataset/                         600 张六类图像
Cluster/Cluster/cluster_labels.json              只用于聚类事后评估
Image_Anomaly_Detection/Image_Anomaly_Detection/  两类图像异常数据
weather.csv                                     10 分钟气象序列
thyroid/thyroid/                                 正常训练样本、带标签测试集
FinanceQA/FinanceQA/agent_workspace/              财务问答公开数据与输入
run_experiments.py                               四任务与跨模态实验
finance_agent/                                  财务问答 Agent、固定 prompt/memory、测试
build_report.py                                 根据实际结果生成 PDF/可编辑报告
verify_results.py                               独立复算指标与边界检查
submission_config.json                          组员、均分方案和仓库链接
output/experiments/                              指标、逐样本预测、图表、环境
output/financeqa/                                派生索引、本地工具检查、后续模型输出
output/report/                                  最终报告和分工表
```

## 环境与一键运行

推荐 Python 3.12；四项必做实验仅使用 CPU，不依赖 GPU、预训练权重和外部图像数据；财务问答使用本地 Ollama 模型和 GPU。
安装后锁定版本记录在 `requirements-lock.txt`，包含实际运行环境的依赖。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.venv\Scripts\python.exe -X utf8 run_experiments.py
.venv\Scripts\python.exe -X utf8 verify_results.py
.venv\Scripts\python.exe -X utf8 build_report.py
```

也可使用 uv：`uv venv --python 3.12 .venv`，再执行 `uv pip install --python .venv\Scripts\python.exe -r requirements-lock.txt`。
已有本作业环境时，直接运行 `run_all.ps1`。

分别运行单项：`python run_experiments.py --task cluster`，`--task image`、`--task weather`、`--task thyroid`。
数据和输出位置可用 `--data-root`、`--output` 修改；默认为代码所在目录和 `output/experiments`。
固定随机种子为 2026。特征缓存位于 `tmp/features`，校验键包括版本、文件路径、大小和修改时间，避免误用过期缓存。

报告生成依赖 Windows 中文字体（默认宋体、黑体、楷体）；其他系统可用 `--font-dir` 指向含 `simsun.ttc`、`simhei.ttf`、`simkai.ttf`、`times.ttf` 的字体目录。

## 四项任务的方法与评估边界

1. **图像无监督聚类**：融合 RGB 缩略图、HSV 直方图、空间颜色统计、HOG、LBP、DCT，各块标准化并按维数平方根归一化，PCA 降到 60 维。比较 KMeans、Ward 和对角协方差 GMM；只按轮廓系数选择主模型。真实标签在模型选择完成后读取，计算 ARI、NMI 和匈牙利对齐 ACC，不能用对齐后的类别训练聚类器。
2. **图像异常检测**：每类 250 张训练图像按固定种子划分为训练 200、验证 50，分层保持正常/异常比例；仅用训练分区拟合标准化和 PCA。比较 RBF SVM 与 ExtraTrees，以验证 AUROC、验证 F1 选择主模型，阈值也仅在验证集选择。另提供只用正常样本拟合编码器的 5-NN + 共形校准，用于跨模态比较。测试标签只用于最终指标。
3. **时间序列预测**：去除重复时刻后，按目标时间切成前 60% 训练、中 20% 验证、后 20% 测试。每个窗口取严格早于目标时刻的 12 个时间点、全部 21 项指标；排除跨时间缺口的窗口以及目标 CO2 缺测的样本。训练区间拟合标准化，输入特征因果前向填充，禁止未来反向填充。Ridge 与 HistGradientBoosting 学习相对上一时刻 CO2 的变化量，验证 RMSE 选型，报告 MAE、RMSE、R²，并和持续值/窗口均值比较。测试区间允许使用预测时已经观测到的历史真实值，这是滚动一步预测，不能解读成整个测试期的递归多步预测。初次运行在时间连续性修正前的结果仅保留在 audit_before_time_cleanup 供追溯，不作为报告正式结果。
4. **无监督疾病判断**：给定正常训练数据再拆 80% 拟合、20% 校准。主方法预先固定为 5-NN，其他比较方法为 LOF、IsolationForest、收缩马氏距离。只用正常样本拟合、共形 p 值阈值预先固定为 0.05，不按测试 F1 挑选模型/阈值。所有比较结果均保留。

跨模态拓展共享 `NormalKNN` 和 `conformal_pvalues`，图像使用特定特征适配器，表格使用数值特征；各模态分别拟合、分别校准，不能把它理解为已训练跨模态共享语义空间。
在正常分布交换性条件下，共形方法提供正常样本误报概率控制的依据；有限校准集、分布漂移、低检出力等限制在报告分析。

## 财务问答拓展：已完成的系统

### 本地 Ollama 配置

`finance_agent/local_model.json` 默认使用本机 `http://127.0.0.1:11434` 的 `qwen3:4b`，Q4_K_M 权重。
实际权重元数据为 **Qwen3-4B-Thinking-2507**，属于思考模型。早期接入所用 `finance-qwen3:4b` 别名与它共享权重，但空思考模板和 think=false 不能可靠关闭该版本的思考。完整基准改用原模型的原生思考接口。
Ollama 原生 `/api/chat` 接口显式设置 16384 上下文、最多生成 8192 token（含内部思考）、temperature=0、seed=2026、think=true，单次 HTTP 超时 600 秒；无需 API 密钥，不会向本地接口发送其他平台密钥。原生 thinking 字段不写入日志或答案。
项目配置文件仅影响本作业，不修改全局用户环境变量。

```powershell
# 首次使用且没有模型时，执行：
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull qwen3:4b
# 默认测试前两道训练题：
.\run_finance_ollama.ps1
# 完整 37 道训练题：
.\run_finance_ollama.ps1 -Split train -Limit 0
# 完整基础版 / 改进版 train、冻结、test 和独立评分：
.venv\Scripts\python.exe -u -X utf8 run_finance_benchmark.py
# 验证并生成完整结果汇总（替换成实际清单路径）：
.venv\Scripts\python.exe -X utf8 summarize_finance_benchmark.py 'output/financeqa/benchmarks/实际批次/benchmark.json'
```

每轮模型请求、返回的 token 用量及实际工具结果同步保存为逐题 JSONL，失败时也保留已经执行的工具日志。
两题测试属于历史开发验证。完整基准包含两版各 37 道 train、各 19 道 test；开发完成后冻结配置，所有作答批次保存后才开始独立评分。
原模型和早期别名均保留，历史接入记录按当时配置保存，不覆盖。完整基准的配置以各批次 `config.json` 和冻结清单为准。
`run_finance_ollama.ps1` 在服务未启动时会尝试隐藏启动本机 Ollama。详见 `output/financeqa/ollama/Ollama接入测试.md` 和逐题真实日志。


实现为真正的模型决策与工具调用循环，模型每轮可自行选择工具、根据错误结果改正或结束，所有题目共用代码。
支持 Chat Completions 兼容端点。`urllib` 负责 HTTP，无需额外安装模型 SDK。

工具：

- `catalog`：当前公司、报告目录、数据库表结构和数据口径。
- `discover_facts`：查找财务指标名称、单位和期间覆盖；改进版加入通用语义别名。
- `sql_query`：只读 SQLite，绑定当前公司的 `:cik`，结果最多 100 行，5 秒查询限时。
- `search_reports`：当前公司本地年报 FTS5/BM25 检索，保留文件名、块号。
- `read_chunk`：读取当前公司指定原文块及相邻上下文。
- `calculate`：仅允许数字、四则运算和括号，不执行代码。

数据准备与验证：

```powershell
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent prepare
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent check-tools
.venv\Scripts\python.exe -X utf8 -m unittest finance_agent.test_agent -v
.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

本目录已执行准备步骤。重复构建需要指定新的 `--artifacts` 目录，避免覆盖已有实验索引。
`prepare` 只解析 `data/filings/*/*.htm`，不访问训练答案、测试答案及评测目录。
本地工具检查覆盖全部 6 家公司；单元测试的模型为明确标注的模拟响应，只验证工具循环和错误恢复，不构成模型作答实验。

模型配置（密钥只放环境变量，不放文件或仓库）：

```powershell
$env:FINANCEQA_BASE_URL = 'https://your-provider.example/v1'
$env:FINANCEQA_MODEL = 'your-model-name'
$env:FINANCEQA_API_KEY = 'your-key-in-local-environment'
```

若使用本地 Ollama，可设 base 为 `http://localhost:11434/v1`，model 为已安装且支持工具调用的模型名，密钥可留空。
也兼容已有 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`DEEPSEEK_API_KEY`，但仍须明确设置模型名和正确 base URL。

先做小批 train 调试，再用同一模型、数据、工具预算和检查器配置比较 baseline/improved：

```powershell
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent run --split train --mode baseline --limit 2
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent run --split train --mode baseline
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent run --split train --mode improved
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent freeze
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent run --split test --mode baseline
.venv\Scripts\python.exe -X utf8 -m finance_agent.agent run --split test --mode improved
```

`freeze` 固定代码、prompt、初始 memory、派生索引和原始数据的 SHA256，正式 test 前核对；正式 test 不能用 `--limit`，必须一次完成 19 题。每题新建模型会话，从同一初始 memory 开始，无跨题学习。
若需修改系统，先完成 train 优化，冻结后再做首次正式 test。查看 test 评分后不再调整主要实验；额外探索单独建实验并说明。

输出位于 `output/financeqa/runs/<mode>/<split>/<UTC时间>/`：完整 `predictions.json`（仅 question_id/answer）、逐题真实工具日志、模型配置、token 用量、耗时和失败记录。运行中逐题保存 `partial_predictions.json` 与 `progress.json`，只有整批结束才保存正式预测数组。
生成、轮数或工具预算耗尽，或模型空输出时，记录真实失败，返回明确标记的 `system-recorded abstention`，不冒充模型财务答案；拒答保留在完整分母中。API 服务失败仍会中止批次并保存失败记录。早期 2048 token 训练批次于第 5 题停止，已保留，未用于正式对照。

baseline/improved 使用相同 HTTP 模型接口、temperature=0、每题最多 10 轮和 20 次工具调用；改进版加入冻结的通用口径 memory 与指标别名，基础工具和数据相同。预处理耗时保存在 preparation.json，与逐题耗时分开。

## 财务问答独立评分

作答 Agent 不读取 `FinanceQA/FinanceQA/evaluation_only/`。整批答案保存后，由独立评测进程执行原始脚本：

```powershell
.venv\Scripts\python.exe FinanceQA\FinanceQA\evaluation_only\evaluate.py --split test --predictions '实际运行目录\predictions.json' --output 'output\financeqa\evaluation\improved-test-format.json' --check-only
.venv\Scripts\python.exe FinanceQA\FinanceQA\evaluation_only\evaluate.py --split test --predictions '实际运行目录\predictions.json' --output 'output\financeqa\evaluation\improved-test.json' --judge-url 'https://your-judge.example/v1/chat/completions' --model 'your-judge-model'
```

检查器的鉴权变量为 `LLM_API_KEY`，与作答模型配置分开；评测输出必须使用新路径，原程序拒绝覆盖旧结果。不修改原始评测程序和答案。
首次正式结果保留，独立评分不得回流到 test 方法设计。训练子集接入检查与完整基准结果分别保存；正式 test 参考答案只由独立评测进程读取，不向作答系统开放。

本机 Ollama 的兼容端点可能在 JSON 前混入额外文本。可用以下独立评分入口启用原生 JSON 模式；它通过临时本机桥接器调用原始 `evaluate.py`，不修改评分脚本、提示词或参考答案，评分后关闭桥接端口：

```powershell
.venv\Scripts\python.exe -X utf8 -m finance_agent.evaluate_ollama --split train --limit 2 --predictions '实际运行目录\predictions.json' --output 'output\financeqa\evaluation\新的训练评分文件.json'
```

本次两题训练子集评分为 2/2 支持；样本极少，且同一本地 4B 模型同时作答和担任检查器，因此只作为接入验证，不能解释为完整任务正确率。直接兼容端点评分的解析失败记录和格式修复前的开发运行均保留，未覆盖。

完整结果见 `output/financeqa/完整训练与测试结果.md` 与 `benchmark_result.json`；逐题原始评分在对应 `benchmarks/<UTC时间>/` 目录中。检查器固定使用 JSON 输出、2048 token 生成上限、相同本地 4B 权重；评分能力与作答能力相关，自动支持率不能直接视为独立验证的正确率。

本次完整实验清单：`output/financeqa/benchmarks/20261030T085941882543Z/benchmark.json`。

| 方法 / 划分 | 题数 | 支持 | 矛盾 | 信息不足 | 自动支持率 | 系统拒答 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 基础版 train | 37 | 31 | 2 | 4 | 83.78% | 0 |
| 改进版 train | 37 | 34 | 1 | 2 | 91.89% | 0 |
| 基础版 test | 19 | 18 | 1 | 0 | 94.74% | 0 |
| 改进版 test | 19 | 15 | 2 | 2 | 78.95% | 2 |

支持率以各划分全部题数为分母；拒答属于信息不足的一部分，不能另加到题数上。改进版训练支持率提高 8.11 个百分点，测试支持率下降 15.79 个百分点；本次测试基础版表现更好。改进版有两题模型空输出并明确拒答，不能据此断言所有下降均由 memory 导致。首次测试结果已保留，查看评分后未调整作答系统或补写答案。

## 报告与提交

`submission_config.json` 已同步用户填写的姓名、学号与三人均分方案。更新资料后执行 `build_report.py` 重新生成报告；`tools/finalize_contribution_form.py` 从用户填写的 Word 原件生成正式分工表，再用 Word 导出 PDF。`build_contribution_form.py` 用于首次创建空白模板，默认拒绝覆盖已有原件。
实验报告包括四任务的问题形式化、特征、模型、参数、实际指标、图表、误差与局限分析，以及两项拓展的实现和当前状态；另生成小组分工 PDF。

课程要求三人一组。压缩包命名为：

`学号1_姓名1_学号2_姓名2_学号3_姓名3_数据挖掘导论2026课程大作业.zip`

提交内容：报告 PDF、代码仓库链接（写在本 README）、姓名与百分比的分工表 PDF。
课程截止时间为 **2026 年 12 月 27 日 23:59（北京时间）**。
小组成员信息和代码仓库链接已填写；课程平台由组长提交最终压缩包。
执行 `python -X utf8 prepare_submission.py --final` 可校验姓名、学号、真实仓库链接和 PDF 占位内容，生成按三位成员信息命名的正式提交包。最终目录为 `output/final-submission/数据挖掘导论2026大作业/`；原草稿保留在 `output/submission/` 供追溯。
两项拓展均提供，但按说明拓展总加分最高仍为 10 分，课程总分按 100 分封顶。
