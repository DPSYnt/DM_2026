# 数据准备

课程原始数据下载地址：<https://bhpan.buaa.edu.cn/link/AA29E06E1DF21C419D9A1F56FFB409B665>。

仓库提供实现、运行配置、预测、真实调用日志和报告。原始数据、模型权重、Python 虚拟环境和临时缓存不随源码上传。复现实验前，从课程网盘下载数据，并按下列目录放在仓库根目录；保留课程包中现有的双层目录。

```text
Cluster/Cluster/dataset/
Cluster/Cluster/cluster_labels.json
Image_Anomaly_Detection/Image_Anomaly_Detection/
weather.csv
thyroid/thyroid/
FinanceQA/FinanceQA/agent_workspace/data/
FinanceQA/FinanceQA/agent_workspace/train/
FinanceQA/FinanceQA/agent_workspace/test/
FinanceQA/FinanceQA/agent_workspace/contracts/
FinanceQA/FinanceQA/evaluation_only/
```

不要把 `__MACOSX` 资源分叉文件作为样本。FinanceQA 的 `evaluation_only/` 只供独立评测进程读取，作答 Agent 不读取参考答案。

环境安装与运行命令见 [README.md](README.md)。报告和结果已随仓库保存，可直接查看；重新运行需要安装依赖并准备上述原始数据。财务问答还需要本地 Ollama 和相应模型。
