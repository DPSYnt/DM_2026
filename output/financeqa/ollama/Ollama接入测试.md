# 本地 Ollama 配置与真实调用测试

- Ollama：0.40.13
- 模型：finance-qwen3:4b
- 本机地址：http://127.0.0.1:11434；原生 /api/chat 接口；无需密钥
- 上下文：16384；最大输出：2048 token；temperature=0；seed=2026；think=false
- 实际运行：计算工具调用检查 + 前两道训练题
- 训练题总耗时：68.97 秒；工具调用：2 次
- 模型用量：{'prompt_tokens': 11579, 'completion_tokens': 5015, 'total_tokens': 16594}
- 原始评测程序的格式检查通过；训练子集自动评分结果另存 evaluation 目录。
- 正式 19 题测试尚未运行；仅两题，且由同一本地 4B 模型担任检查器，不能据此推断完整数据集正确率。

运行命令：`powershell -ExecutionPolicy Bypass -File .\run_finance_ollama.ps1`

真实结果目录：`output/financeqa/runs/improved/train/20261029T161323447801Z`

## FQA-1640147-01
工具：search_reports；轮数：2；耗时：30.51 秒

The company's major strategic initiative to drive future growth is its **corporate development program**, which involves investing in companies across different maturity stages (from early-growth stage to established revenue streams) to support key business initiatives. This initiative is explicitly described in the 2024 Annual Report (snow-20240131.htm), where the company states: *"As part of our corporate development program, we invest in companies to support our key business initiatives."* The program includes strategic investments in equity securities subject to periodic impairment analyses and potential consolidation, with the goal of achieving strategic synergies and exits in favorable market conditions. The 2025 report further details ongoing activity in this area, including impairments and unrealized gains/losses on strategic investments. 

**Evidence**:  
- Source: `filings/1640147/snow-20240131.htm` (id 721, ordinal 79)  
- Key excerpt: *"As part of our corporate development program, we invest in companies to support our key business initiatives."*  
- Context: Strategic investments are monitored for impairment risks and market volatility, with exits dependent on favorable market conditions.

## FQA-1640147-02
工具：search_reports；轮数：2；耗时：38.46 秒

The company's geographic and cloud footprint is expanding through strategic investments in international regions and public cloud deployments. Key evidence from recent reports:

1. **Geographic Expansion**: 
   - The company is actively expanding into **EMEA (Europe, Middle East, Africa), Asia-Pacific and Japan (APJ), and Latin America** (per *snow-20250131.htm* and *snow-20240131.htm*).
   - International revenue grew from **23% of total revenue in fiscal year 2024** (January 31, 2024) to **24% in fiscal year 2025** (January 31, 2025) (*snow-20250131.htm*, ordinal 99).

2. **Cloud Footprint Growth**:
   - Investments in **public cloud deployments** across global regions to support expanding customer bases (*snow-20250131.htm*, ordinal 25).
   - Increased focus on **data security and compliance** as geographic expansion accelerates, with risks noted for cybersecurity, regulatory environments, and infrastructure disruptions (*snow-20240131.htm*, ordinal 731).

3. **Strategic Priorities**:
   - Targeting **China** as a key market for expansion (*snow-20250131.htm*, ordinal 99).
   - Building partnerships and technical capabilities to support global cloud adoption (*snow-20250131.htm*, ordinal 25).

**Uncertainty**: No explicit metrics for cloud infrastructure scale (e.g., data centers, server capacity) are disclosed. The geographic expansion is driven by revenue trends and strategic initiatives, but the exact impact on cloud footprint (e.g., operational costs, scalability) requires deeper technical reporting.

*Evidence sources*: `snow-20240131.htm` (fiscal year 2024 financials), `snow-20250131.htm` (fiscal year 2025 updates).

## 训练子集独立评分
检查器完成：True；支持：2/2；API 失败：0。
评分进程读取训练参考答案；作答系统不读取参考答案。原始评分脚本和提示词保持不变，临时本机桥接器只启用 Ollama JSON 输出模式并在评分后关闭。
