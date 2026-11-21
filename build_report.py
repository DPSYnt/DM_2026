"""Generate the course PDF, editable Markdown and honest contribution form."""
from __future__ import annotations
import argparse
from html import escape
import json
from pathlib import Path
import textwrap
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,
    Image,PageBreak,KeepTogether)

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'output/report'
EXP=ROOT/'output/experiments'


def configure_fonts(directory):
    for name,file,sub in [('Song','simsun.ttc',0),('Hei','simhei.ttf',0),('Kai','simkai.ttf',0),('Times','times.ttf',0)]:
        pdfmetrics.registerFont(TTFont(name,str(directory/file),subfontIndex=sub))
    pdfmetrics.registerFontFamily('Song',normal='Song',bold='Hei',italic='Kai',boldItalic='Hei')


def f(value,n=4):return f'{value:.{n}f}'
def pct(value):return f'{100*value:.2f}%'


class Report:
    def __init__(self):
        self.story=[];self.md=[]
        self.styles={
            'body':ParagraphStyle('Body',fontName='Song',fontSize=10.5,leading=16.5,spaceAfter=6,alignment=TA_JUSTIFY,wordWrap='CJK'),
            'title':ParagraphStyle('Title',fontName='Hei',fontSize=16,leading=23,spaceAfter=9,alignment=TA_CENTER,wordWrap='CJK'),
            'en_title':ParagraphStyle('EnglishTitle',fontName='Times',fontSize=14,leading=17,spaceAfter=9,alignment=TA_CENTER),
            'h1':ParagraphStyle('Heading1',fontName='Hei',fontSize=12,leading=18,spaceBefore=9,spaceAfter=7,keepWithNext=True,wordWrap='CJK'),
            'h2':ParagraphStyle('Heading2',fontName='Hei',fontSize=10.5,leading=16,spaceBefore=7,spaceAfter=5,keepWithNext=True,wordWrap='CJK'),
            'caption':ParagraphStyle('Caption',fontName='Song',fontSize=9,leading=12,spaceBefore=3,spaceAfter=8,alignment=TA_CENTER,wordWrap='CJK'),
            'cell':ParagraphStyle('Cell',fontName='Song',fontSize=8.5,leading=12,wordWrap='CJK'),
            'small':ParagraphStyle('Small',fontName='Song',fontSize=9,leading=14,spaceAfter=5,wordWrap='CJK'),
            'english':ParagraphStyle('English',fontName='Times',fontSize=10.5,leading=13.5,spaceAfter=6,alignment=TA_JUSTIFY),
            'abstract':ParagraphStyle('Abstract',fontName='Kai',fontSize=10.5,leading=15.5,spaceAfter=7,wordWrap='CJK')}
    def p(self,text,style='body'):
        self.story.append(Paragraph(escape(str(text)).replace('\n','<br/>'),self.styles[style]));self.md.append(str(text)+'\n')
    def h(self,text,level=1):
        self.p(text,'h1' if level==1 else 'h2');self.md[-1]='#'*(level+1)+' '+text+'\n'
    def page(self):self.story.append(PageBreak());self.md.append('\n---\n')
    def table(self,headers,rows,widths=None,caption=None):
        if caption:self.p(caption,'caption')
        data=[[Paragraph(escape(str(v)),self.styles['cell']) for v in row] for row in [headers]+rows]
        usable=A4[0]-112
        if widths is None:widths=[usable/len(headers)]*len(headers)
        t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([
            ('LINEABOVE',(0,0),(-1,0),.8,colors.black),('LINEBELOW',(0,0),(-1,0),.4,colors.black),
            ('LINEBELOW',(0,-1),(-1,-1),.8,colors.black),('VALIGN',(0,0),(-1,-1),'TOP'),
            ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),
            ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5)]))
        self.story.extend([t,Spacer(1,8)])
        self.md+=['| '+' | '.join(map(str,headers))+' |','| '+' | '.join(['---']*len(headers))+' |']
        self.md+=['| '+' | '.join(map(str,row))+' |' for row in rows];self.md.append('')
    def fig(self,name,width=475,height=None,caption=''):
        path=EXP/'figures'/name
        from PIL import Image as PILImage
        with PILImage.open(path) as im:w,h=im.size
        if height is None:height=width*h/w
        else:width=min(width,height*w/h);height=width*h/w
        image=Image(str(path),width=width,height=height)
        image.hAlign='CENTER'
        self.story.append(KeepTogether([image,Paragraph(escape(caption),self.styles['caption'])]))
        self.md.append(f'![{caption}](../experiments/figures/{name})\n')
    def save(self,path):
        doc=SimpleDocTemplate(str(path),pagesize=A4,leftMargin=56,rightMargin=56,topMargin=46,bottomMargin=46,
            title='数据挖掘导论2026课程大作业实验报告',author=getattr(self,'author','数据挖掘导论2026课程作业小组'))
        def footer(canvas,doc):
            canvas.setFont('Song',8);canvas.setFillColor(colors.HexColor('#5c5c5c'))
            canvas.drawString(56,25,'数据挖掘导论 2026 | 可复现实验报告')
            canvas.drawRightString(A4[0]-56,25,str(doc.page))
        doc.build(self.story,onFirstPage=footer,onLaterPages=footer)


def make_report(results,config):
    c=results['cluster'];im=results['image'];w=results['weather'];t=results['thyroid']
    cm=c['metrics'][c['primary']];wm=w['metrics'][w['primary']];tm=t['metrics'][t['primary']]
    local_path=ROOT/'output/financeqa/ollama/test_result.json'
    local=json.loads(local_path.read_text('utf-8')) if local_path.exists() else None
    benchmark_path=ROOT/'output/financeqa/benchmark_result.json'
    benchmark=json.loads(benchmark_path.read_text('utf-8')) if benchmark_path.exists() else None
    local_cn='本地 Ollama 已完成真实推理、两道训练题的工具调用与训练子集评分，完整批次和正式测试仍待运行。' if local else '财务问答按用户要求暂缓真实模型作答和独立评分。'
    if benchmark:
        local_cn='本地 Ollama 已完成基础版与改进版各 37 道训练题、19 道测试题及独立进程自动评分；评分模型与作答模型相同，自动支持率存在检查器能力限制。'
    r=Report()
    r.p('多模态数据的聚类、异常检测与时间序列预测','title')
    r.p('数据挖掘导论 2026 课程大作业实验报告','title')
    authors='  '.join(f'{m["name"]}（{m["student_id"]}）' for m in config['members'])
    r.author='、'.join(m['name'] for m in config['members'])
    r.p(authors,'caption')
    r.p('Clustering, Anomaly Detection and Time-Series Forecasting\nfor Multimodal Data','en_title')
    r.p(f'实验日期：{config["experiment_date"]}    随机种子：2026    运行设备：CPU；财务模型使用本地 GPU','caption')
    r.p('摘要  本文面向课程提供的工业图像、气象序列和脱敏甲状腺数据，完成四项必做任务，并实现两项拓展。图像聚类融合颜色、空间结构、梯度、纹理和频域特征，采用主成分分析与无监督聚类，真实类别仅用于事后评价。图像异常检测采用训练集内部验证选择分类器和阈值；时间序列预测以过去十二个时刻的全部指标预测下一时刻二氧化碳浓度，使用严格的时间顺序划分和训练区间标准化；疾病判断仅学习正常样本，使用最近邻异常分数和独立正常校准集。跨模态拓展共享距离评分与共形校准接口，分别适配图像和表格表示。财务问答拓展实现本地年报检索、只读数据库查询、数值计算及模型自主工具调用循环。四项实验实际运行并保存逐样本结果，报告同时分析基线、误报漏报与适用边界；'+local_cn,'abstract')
    r.p('关键词  无监督聚类；图像异常检测；时间序列预测；疾病判断；共形校准；财务问答 Agent','abstract')
    english=(
        'Abstract  This report presents reproducible experiments on the industrial image, weather, and thyroid datasets supplied for the 2026 introductory data mining course. '
        'The image clustering pipeline combines color, spatial statistics, gradient histograms, local texture and frequency information, followed by principal component analysis and unsupervised clustering. '
        'Ground-truth image classes are consulted only after the clustering method has been selected without labels. '
        'The image anomaly detection experiment uses a stratified validation partition within the provided training set to choose a classifier and a decision threshold. '
        'Weather forecasting predicts the next carbon dioxide observation from all twenty-one variables measured over the preceding twelve time points. '
        'Training, validation and test targets follow chronological order, and preprocessing uses training information only. '
        'Thyroid disease detection learns exclusively from normal training observations and calibrates nearest-neighbor anomaly scores on a separate normal partition. '
        'A shared scoring and conformal calibration interface provides an operational framework for both image and tabular anomalies, without claiming that their semantic representations have been aligned. '
        'The financial question answering extension implements local annual-report retrieval, read-only financial database queries, safe arithmetic, and a model-controlled tool execution loop. '
        'All four required experiments are executed and their sample-level predictions, evaluation metrics, figures and software versions are retained for independent verification. '
        'Following the user’s instruction, real language-model inference and independent financial answer grading are deferred until model configuration is supplied. '
        'The analysis explicitly discusses baseline comparisons, validation decisions, false alarms, missed detections and the limitations of distributional assumptions.')
    r.p(english,'english')
    if local:
        r.story.pop();r.md.pop()
        r.p(english.replace('Following the user’s instruction, real language-model inference and independent financial answer grading are deferred until model configuration is supplied.',
            ('Both financial agent variants completed all 37 training and 19 test questions, followed by separate automatic evaluation; the same local 4B model serves as answerer and judge.' if benchmark else 'Local Ollama inference, tool-call tests and automated grading on two training questions have been completed; full benchmark runs and formal test grading remain pending.')),'english')
    r.p('Key words  clustering; anomaly detection; time-series forecasting; conformal calibration; financial question answering','english')
    r.page()

    r.h('1 任务概述与实验协议')
    r.p('本作业覆盖四项各 25 分的必做任务。按用户补充要求，两项拓展均实现；课程说明中的拓展加分上限仍为 10 分，总分按 100 分封顶。本文只把实际运行结果计为实验结论，明确区分财务系统接入验证与正式独立评分。')
    r.h('1.1 数据规模与可使用的信息',2)
    r.table(['Task','Dataset','Training / evaluation'],[
        ['Clustering',f'{c["n"]} images, 6 categories','All images unlabeled; labels for evaluation'],
        ['Image anomaly','hazelnut / zipper',f'250 train each; {im["hazelnut"]["test_n"]} / {im["zipper"]["test_n"]} test'],
        ['Forecasting',f'{w["n"]} timestamps, {w["features"]} variables','Chronological 60% / 20% / 20%'],
        ['Thyroid',f'{t["train_n"]+t["test_n"]} rows, 6 variables',f'{t["train_n"]} normal train; {t["test_n"]} test'],
        ['FinanceQA','6 companies, 9 annual reports','37 train / 19 test per variant completed' if benchmark else ('2 train integration tests completed' if local else '37 train / 19 test; no model run yet') ]],[95,150,238],caption='表1 数据集规模与实验协议 / Table 1 Datasets and evaluation protocol')
    r.h('1.2 可复现性与防止信息泄漏',2)
    r.p('所有随机过程固定为种子 2026，四项必做任务采用 CPU 计算，本地财务模型使用 GPU。图像聚类在读取真实类别前完成拟合和无标签选型；图像异常检测仅在训练内部验证集选型；天气数据禁止随机打乱；疾病模型和阈值在读取疾病测试标签前固定。测试指标仅用于报告，不能据此声称已进一步优化主方法。')
    r.p('预处理、模型输出、逐样本预测、图表和环境版本均另存，不覆盖原始数据。表中疾病和工业图像的标签属于课程数据中的任务定义，不能据此推断真实临床诊断能力或工业部署可靠性。')
    r.h('1.3 总体指标摘要',2)
    r.table(['Task','Primary method','Main test / evaluation metric'],[
        ['Clustering',c['primary'],f'ARI={f(cm["ari"])}; NMI={f(cm["nmi"])}; ACC={f(cm["accuracy"])}'],
        ['Hazelnut',im['hazelnut']['primary'],f'AUROC={f(im["hazelnut"]["metrics"][im["hazelnut"]["primary"]]["roc_auc"])}'],
        ['Zipper',im['zipper']['primary'],f'AUROC={f(im["zipper"]["metrics"][im["zipper"]["primary"]]["roc_auc"])}'],
        ['CO2 forecast',w['primary'],f'RMSE={f(wm["rmse"],3)} ppm; MAE={f(wm["mae"],3)} ppm'],
        ['Thyroid',t['primary'],f'AUROC={f(tm["roc_auc"])}; F1={f(tm["f1"])}']],[90,160,233])
    r.page()

    r.h('2 图像无监督聚类')
    r.h('2.1 问题形式化与图像表示',2)
    r.p('给定无标签图像集合 X={x_i}，寻找簇分配 c_i∈{1,…,6}，使同簇样本在表示空间中接近、异簇样本尽可能分离。六个真实类别为 bottle、cable、leather、pill、tile、transistor；类别数量由题目给定，类别名称和真实标签不参与特征变换或聚类训练。')
    r.p(f'图像统一转换为 RGB 并缩放到 128×128。提取六类特征：16×16 RGB 缩略图、每通道 16 箱 HSV 直方图、4×4 空间网格颜色均值和标准差、9 方向 HOG、16 邻点均匀 LBP 直方图、去除直流项的 12×12 DCT 系数。拼接前逐块标准化，并除以该块维数的平方根，减少高维特征块的支配作用。总维数为 {c["feature_dim"]}，PCA 保留 60 维，解释方差比例为 {pct(c["pca_variance"])}。')
    r.h('2.2 聚类方法与无标签选型',2)
    r.p('RGB 基线对缩略图标准化后 PCA 到 40 维，再运行 KMeans。融合特征比较 KMeans（50 次初始化）、Ward 凝聚聚类和对角协方差高斯混合模型（5 次初始化），簇数均为 6。只在三个融合特征模型间按轮廓系数最大值选型；不同表示上的轮廓系数不直接用于跨表示选型。')
    r.p('KMeans 最小化簇内平方距离；Ward 每次合并使簇内离差增加最小的两簇；高斯混合模型假设数据由多个对角协方差高斯分布混合生成。三者对簇形状的假设不同，比较可检验特征表示是否形成近似紧凑、可分的簇。')
    r.table(['Method','Silhouette','ARI','NMI','ACC'],[[name,f(m['silhouette']),f(m['ari']),f(m['nmi']),f(m['accuracy'])] for name,m in c['metrics'].items()],[195,72,72,72,72],caption='表2 图像聚类结果 / Table 2 Image clustering results')
    r.p(f'主方法为 {c["primary"]}。ARI 校正随机一致性，NMI 衡量真实类别与簇的互信息；ACC 使用匈牙利算法完成簇编号与类别的事后最优匹配，仅是评价映射。主方法 ACC={pct(cm["accuracy"])}，映射后有 {round(c["n"]*(1-cm["accuracy"]))} 张图像与真实类别不一致。')
    r.p('本数据中四个方法均实现完全聚类，RGB 基线已经达到相同外部指标，因此不能声称融合特征带来已测得的准确率提升。结果说明当前六类图像的外观差异足以被这些表示分离，不能推广为对更复杂图像类别也必然有效。')
    r.page()
    r.h('2.3 聚类可视化与误差分析',2)
    r.fig('cluster_confusion.png',width=365,height=225,caption='图1 事后匹配的聚类混淆矩阵 / Fig. 1 Aligned clustering confusion matrix')
    r.fig('cluster_examples.png',width=355,height=355,caption='图2 每簇距中心最近的五张图像 / Fig. 2 Five representative images per cluster')
    r.p('六个簇各选取距中心最近的五张代表图，未用真实类别筛选。PCA 二维分布另存 cluster_pca.png。当前数据中不存在映射后的错分；潜在局限仍包括视角、背景和前景比例变化，以及手工特征缺少深度语义不变性。','small')
    r.page()

    r.h('3 图像异常检测')
    r.h('3.1 形式化、训练划分与特征',2)
    r.p('对每个工业类别分别学习评分函数 s(x)，分数越大越可能异常，阈值判定为 1[s(x)≥τ]。提供的每类训练集含 200 张正常、50 张异常，允许监督建模。固定种子分层划分后，模型拟合集为 160 正常+40 异常，验证集为 40 正常+10 异常；两个工业类别独立训练。')
    r.p('使用与聚类一致的六块图像特征，但缩放器只拟合训练分区，PCA 也仅在该分区拟合并保留 80 维。比较 class_weight=balanced 的 RBF SVM（C=0.1、1、10、100，gamma=scale）和 400 棵树、叶节点至少 2 个样本的 ExtraTrees。先按验证 AUROC、再按验证 F1 选型，每个模型的阈值通过验证 F1 最大化确定；相同 F1 时取较高阈值。')
    r.h('3.2 验证选择与正式测试结果',2)
    for cat in ['hazelnut','zipper']:
        v=im[cat];main=v['metrics'][v['primary']]
        chosen=next(x for x in v['candidates'] if x['name']==v['primary'])
        r.p(f'{cat}：主模型 {v["primary"]}，验证 AUROC={f(chosen["validation_auc"])}，验证 F1={f(chosen["validation_f1"])}。测试共 {v["test_n"]} 张，其中异常 {v["test_anomaly_n"]} 张，测试 AUROC={f(main["roc_auc"])}，AP={f(main["average_precision"])}，F1={f(main["f1"])}。')
    rows=[]
    for cat in ['hazelnut','zipper']:
        for name,m in im[cat]['metrics'].items():rows.append([cat,name,f(m['roc_auc']),f(m['average_precision']),f(m['f1'])])
    r.table(['Category','Method','AUROC','AP','F1'],rows,[70,185,76,76,76],caption='表3 图像异常检测测试结果 / Table 3 Image anomaly detection on test images')
    r.p('NormalKNN_conformal 只使用正常训练样本，使用独立拟合的正常特征缩放器和 60 维 PCA，异常训练标签不参与表示学习；这与监督分类器的信息条件不同，比较反映标注和表示方式的综合影响，不能归因于单一算法。','small')
    r.page()
    r.h('3.3 排序性能、固定阈值与局限',2)
    r.fig('image_roc.png',height=210,caption='图3 两类别的 ROC 曲线 / Fig. 3 ROC curves by industrial category')
    r.table(['Category','TN','FP','FN','TP','Precision','Recall'],[[cat,*sum(im[cat]['metrics'][im[cat]['primary']]['confusion_matrix'],[]),
        f(im[cat]['metrics'][im[cat]['primary']]['precision']),f(im[cat]['metrics'][im[cat]['primary']]['recall'])] for cat in ['hazelnut','zipper']],[88,50,50,50,50,98,97],caption='表4 主模型固定阈值表现 / Table 4 Primary models at validation-selected thresholds')
    r.fig('image_examples.png',height=235,caption='图4 错分样本优先及高分样本示例 / Fig. 4 Errors first and high-score test images')
    r.p('AUROC 衡量所有阈值下的排序质量，AP 更关注异常类检索，F1 和召回率反映已固定阈值的分类效果。较高 AUROC 并不保证验证阈值能在另一分布的测试集上获得较高 F1。每类验证异常只有 10 张，阈值方差较大；局部划痕、裂纹可能在全局直方图或 PCA 压缩后减弱。本文未使用像素掩码，因此只评价图像级异常，不能报告像素级定位效果。')
    r.page()

    r.h('4 时间序列预测')
    r.h('4.1 预测定义与因果预处理',2)
    r.p('记 x_t∈R²¹ 为时刻 t 的气象向量，目标 y_t 为 CO2 (ppm)。对每个 t≥12 构建 W_t=[x_(t-12),…,x_(t-1)]∈R^(12×21)，预测 y_t。模型输入展平为 252 维，绝不包含目标时刻 t 的任何指标。数据每 10 分钟记录一次，12 点对应过去 2 小时。')
    r.p(f'原始数据 {w["original_n"]} 行、{w["features"]} 个数值指标，原始空值单元 {w["missing_cells"]} 个，重复时间 {w["duplicate_dates"]} 个，非 10 分钟间隔 {w["irregular_intervals"]} 个。去除重复后保留 {w["n"]} 行。小于等于 -999 的缺测标记计数为 {w["sentinel_counts"]}。特征采用因果前向填充，序列开头仍缺失则用训练中位数；标准化仅拟合训练时间段。缺测目标不用于学习或评价，共排除 {w["missing_target_exclusions"]} 个；另排除 {w["gap_window_exclusions"]} 个跨越时间缺口的窗口，保证输入与目标构成连续的 10 分钟序列。')
    s=w['splits']
    r.table(['Partition','Target count','Boundary'],[
        ['Train',s['train_targets'],f'Ends {s["train_end"]}'],
        ['Validation',s['validation_targets'],f'Starts {s["validation_start"]}'],
        ['Test',s['test_targets'],f'{s["test_start"]} to {s["test_end"]}']],[90,90,303],caption='表5 按目标时间划分序列 / Table 5 Chronological target partitions')
    r.h('4.2 回归模型与验证选型',2)
    r.p('持续值基线预测 y_t=y_(t-1)，窗口均值基线取过去 12 次 CO2 均值。学习模型预测增量 Δy_t=y_t-y_(t-1)，最终加回上一时刻 CO2。Ridge 使用 L2 正则化，alpha∈{0.1,1,10,100,1000,10000}；HistGradientBoosting 使用 180 轮、学习率 0.05、叶节点数 7 或 15、最小叶样本 40、L2=10，不使用随机内部验证划分。两类学习模型均使用全部 252 个历史输入。')
    r.p(f'主模型由验证 RMSE 最小值选择，为 {w["primary"]}。选择后保留原先只在前 60% 时间数据上拟合的模型，不重拟合到验证区间，避免改变预处理或选择规则。测试时可以利用已经发生的历史真实观测，因此评价的是滚动一步预测。')
    r.table(['Method','Test MAE (ppm)','Test RMSE (ppm)','Test R²'],[[name,f(m['mae'],3),f(m['rmse'],3),f(m['r2'])] for name,m in w['metrics'].items()],[205,93,100,85],caption='表6 时间序列测试误差 / Table 6 One-step CO2 forecast errors')
    r.page()
    r.h('4.3 预测误差与基线比较',2)
    r.fig('weather_forecast.png',height=285,caption='图5 按时间排列的测试预测和残差 / Fig. 5 Test forecasts and residuals over time')
    r.fig('weather_errors.png',height=225,caption='图6 预测散点与误差分布 / Fig. 6 Prediction scatter and residual histogram')
    change=w['persistence_improvement_percent']
    r.p(f'主方法测试 RMSE={f(wm["rmse"],3)} ppm，MAE={f(wm["mae"],3)} ppm，R²={f(wm["r2"])}。相对持续值基线，RMSE 的变化按 (基线-模型)/基线计算为 {f(change,2)}%；正值表示改进、负值表示退步。邻近时刻 CO2 的强自相关使持续值本身具备竞争力，必须同时报告该基线。')
    r.p('瞬时突变会造成较大残差，平方误差对少数尖峰更敏感；季节变化也会导致前期训练与后期测试分布不同。验证最优并不保证测试最优，本文不按测试表现改选方法。当前结果不代表未来 2 小时的多步预测，也不代表长达整个测试期的自由滚动预测。')
    r.page()

    r.h('5 无监督疾病判断')
    r.h('5.1 正常分布学习与判定形式化',2)
    r.p(f'训练数据仅有正常样本 {t["train_n"]} 个，测试 {t["test_n"]} 个，其中患病 {t["disease_n"]} 个，患病比例 {pct(t["disease_prevalence"])}。每个样本 6 个脱敏特征，不能对匿名指标附加生理含义。学习正常分布后，将偏离正常模式的样本视为可能异常；异常性与疾病标签有关，但并非严格等价。')
    r.p(f'固定种子把正常训练样本拆成 {t["fit_n"]} 个拟合样本和 {t["calibration_n"]} 个校准样本。缺失值中位数、标准化只在拟合分区估计。主方法预先固定为 5-NN，异常分数是标准化空间中 5 个最近正常邻居距离的均值。另比较 LOF（20 邻居，novelty=True）、IsolationForest（400 棵树）与 Ledoit-Wolf 收缩马氏距离。')
    r.h('5.2 独立校准与固定阈值',2)
    r.p('设正常校准分数为 c_1,…,c_m。测试分数 s 的共形 p 值定义为 p(s)=(1+Σ_j 1[c_j≥s])/(m+1)，当 p(s)≤0.05 时标记异常。分数并列采用大于等于计数，保证判定规则保守且明确。模型、k 和 alpha 均未使用患病标签选择；比较方法也各自在相同正常校准分区确定阈值。')
    r.table(['Method','AUROC','AP','F1','Precision','Recall'],[[name,f(m['roc_auc']),f(m['average_precision']),f(m['f1']),f(m['precision']),f(m['recall'])] for name,m in t['metrics'].items()],[158,65,65,65,65,65],caption='表7 正常样本训练的疾病判断 / Table 7 Normal-only thyroid anomaly detection')
    r.fig('thyroid_roc_scores.png',height=205,caption='图7 疾病检测 ROC 与最近邻分数分布 / Fig. 7 Thyroid ROC and nearest-neighbor score distributions')
    r.p(f'主方法 AUROC={f(tm["roc_auc"])}、AP={f(tm["average_precision"])}、F1={f(tm["f1"])}、召回率={f(tm["recall"])}。这些指标是在给定测试集上的一次评价。不同算法可能有更高测试分数，但不能据此倒选主方法并将其当作无标签调参。')
    r.page()
    r.h('5.3 误报、漏报与阈值敏感性',2)
    r.fig('thyroid_confusion.png',height=265,caption='图8 固定 alpha=0.05 的疾病判断 / Fig. 8 Thyroid decisions at fixed alpha=0.05')
    r.table(['Alpha','F1','Precision','Recall','Balanced accuracy'],[[f(a['alpha'],3),f(a['f1']),f(a['precision']),f(a['recall']),f(a['balanced_accuracy'])] for a in t['alpha_sensitivity']],[75,95,100,100,113],caption='表8 事后阈值敏感性分析 / Table 8 Post-hoc threshold sensitivity, not model selection')
    tn,fp=tm['confusion_matrix'][0];fn,tp=tm['confusion_matrix'][1]
    r.p(f'主模型产生真阴性 {tn}、假阳性 {fp}、假阴性 {fn}、真阳性 {tp}，测试正常样本误报率为 {pct(fp/(tn+fp))}。较大的 alpha 通常增加检出和误报，较小的 alpha 更保守。此表只展示已固定模型的事后敏感性，不使用最优测试 F1 替换正式 alpha=0.05 结果。')
    r.p('正常样本可能包含多个亚群，最近邻能描述局部几何，马氏距离的整体椭球假设则较强。高维噪声、异常与正常重叠、正常训练样本代表性不足都可能导致误判。测试阳性比例较低时，仅报告准确率会掩盖漏诊，因此同时使用 AUROC、AP、F1、精确率、召回率和混淆矩阵。当前模型只用于课程数据分析，未经过临床验证。')
    r.page()

    r.h('6 拓展一：跨模态异常检测统一框架')
    r.h('6.1 可统一的计算接口与不可混同的语义',2)
    r.p('工业图像与医疗表格均可表示为“从正常参考集学习评分，再在未知样本上判定偏离”。两者的异常语义不同：工业缺陷常表现为局部纹理或几何破坏，疾病异常可能是多项测量的联合偏移；图像具有空间结构和高维冗余，脱敏表格的六维指标没有天然的空间邻接。因此统一评分与校准接口是可行的，直接把原始数据拼接到同一距离空间则缺少依据。')
    r.p('实现路径为：模态适配器 φ_m(x) → 仅正常样本拟合的标准化/降维 → 共享 NormalKNN(k=5) → 共享 conformal_pvalues → 固定 alpha=0.05 判定。图像编码器只在正常拟合子集训练 PCA，表格直接使用训练标准化后的数值特征。每种模态分别建立正常参考集和校准集，不跨类别混合原始异常分数。')
    r.table(['Modality','Normal fit / calibration','AUROC','AP','F1'],[
        ['Image: hazelnut','160 / 40',*[f(im['hazelnut']['metrics']['NormalKNN_conformal'][k]) for k in ['roc_auc','average_precision','f1']]],
        ['Image: zipper','160 / 40',*[f(im['zipper']['metrics']['NormalKNN_conformal'][k]) for k in ['roc_auc','average_precision','f1']]],
        ['Tabular: thyroid',f'{t["fit_n"]} / {t["calibration_n"]}',*[f(tm[k]) for k in ['roc_auc','average_precision','f1']]]
    ],[125,145,71,71,71],caption='表9 同一距离与校准接口的跨模态结果 / Table 9 Shared scoring and calibration across modalities')
    r.p('同一接口在不同模态上的检出力差异明显：榛子只检出 15 个异常中的 2 个，拉链检出 15 个中的 11 个，疾病检出 94 个中的 90 个。榛子结果提示全局视觉表示和保守阈值的组合会漏掉大量局部缺陷，因此“框架统一”不能被解读为“效果一致”或已解决跨模态表征问题。')
    r.h('6.2 校准含义与适用条件',2)
    r.p('不同模态距离分数的尺度通常不同，共形 p 值将“相对各自正常样本有多异常”映射到统一判定尺度。若正常校准样本与未来正常样本满足交换性，且评分器在校准前已经固定，则可对正常样本误报概率给出有限样本控制依据。这个结论不保证检出率，也不等于“p 是患病或缺陷概率”。')
    r.p(f'图像正常校准只有 40 张，p 值最小为 1/41≈0.0244，粒度较粗；疾病校准为 {t["calibration_n"]} 个，分辨率更细。有限校准与测试抽样的随机性会使观测误报比例偏离 5%，视角或人群分布变化也可能破坏交换性，不能只凭误报偏离就断言发生漂移。若编码器未保留微小缺陷，即使校准正确也可能无法检测。')
    r.h('6.3 结论与可检验的改进方向',2)
    r.p('本实验验证的是工程接口统一，而非未经配对训练即可获得跨模态语义对齐。后续可使用图像局部 patch 编码器、对表格采用领域合理的距离度量，并用更多正常样本校准；若使用正常与异常标签，可共享“表示器+二分类头”的训练流程，但标签需求和误报控制结论将随之改变。这些改进尚未在当前测试集上实施。')
    r.page()

    r.h('7 拓展二：企业财务问答 Agent 系统')
    r.h('7.1 数据边界、系统输入和模型自主决策',2)
    r.p('系统接收 question_id、company_cik 和英文 question。公开数据包括六家公司财务 SQLite 数据库和九份年报正文，train 共 37 题、test 共 19 题。索引准备只读取数据库和年报，不读取测试参考答案；作答程序没有评分器接口，也不会把评分结果加入检索目录或 memory。')
    r.p('每题建立新的模型会话。模型根据当前问题与工具结果，决定调用 catalog、discover_facts、sql_query、search_reports、read_chunk、calculate 中的一项或多项，并决定是否继续或给出最终答案。模型在行动选择中发挥作用，代码不按题号预设 SQL、计算步骤或答案。普通 API 工具调用循环由代码维护，每题最多 10 轮、20 次工具调用。')
    r.table(['Tool','Purpose'],[
        ['catalog','Current company, report catalog, public schema and business rules'],
        ['discover_facts','Discover concept names, units and coverage; optional semantic aliases'],
        ['sql_query','Read-only financial query, bound :cik, 100 rows, 5 s timeout'],
        ['search_reports','Company-scoped full-text/BM25 retrieval with source IDs'],
        ['read_chunk','Read company-scoped evidence and neighboring paragraphs'],
        ['calculate','Numeric +, -, *, / and parentheses; AST rejects executable code']],[125,358],caption='表10 财务 Agent 的可调用工具 / Table 10 Tools available to the financial agent')
    r.h('7.2 资料组织、口径检查与优化',2)
    prep=json.loads((ROOT/'output/financeqa/artifacts/preparation.json').read_text('utf-8'))
    r.p(f'HTML 解析保留段落、表格行与单元格边界，去掉 script、style 和内联 XBRL header。按约 1800 字符切块，并保留约 200 字符重叠，九份文件共生成 {prep["total_chunks"]} 个块；每块记录公司、源文件、顺序与唯一 ID，建立 SQLite FTS5 索引。索引耗时 {f(prep["elapsed_seconds"],2)} 秒，与逐题模型耗时分别记录。')
    r.p('基础版使用同一数据和工具；改进版加入固定的通用财务 memory 和指标别名，提高自然语言到财务 tag 的可发现性。两版保持模型、temperature=0、最大轮数与工具预算一致。memory 提醒模型检查单位、真实 end_date、年度/季度、重复披露和指标定义，不能把缺失值当作零，也不能仅凭 fiscal_year 推断流量所属年度。')
    r.page()
    r.h('7.3 完整训练与测试结果' if benchmark else '7.3 已完成的验证与尚未运行的实验',2)
    r.p('本地工具已对六家公司实际运行：读取公司目录、发现营收相关指标、执行只读 SQL、检索年报和计算表达式。原始财务数据库 SHA256 在运行前后相同。单元测试验证只读查询约束、跨公司原文读取隔离、拒绝代码执行的计算器、错误恢复，以及 Ollama 消息转换。单元测试模拟器仅验证程序逻辑，与另行保存的真实模型调用日志区分。')
    r.table(['Deliverable','Status'],[
        ['Reusable agent code / prompts / initial memory','Implemented'],
        ['9-report index and 6-company local tool validation','Executed; passed'],
        ['Mocked tool-loop / failure-recovery unit tests','10 tests passed; separate from model inference' if benchmark else '7 tests passed; separate from model inference'],
        ['Real train predictions, usage and model logs','37 questions per variant completed' if benchmark else ('First 2 train questions completed with Ollama' if local else 'Deferred: model configuration requested later')],
        ['Frozen formal test predictions (19 questions)','19 questions per variant completed' if benchmark else 'Not generated; no fabricated answers'],
        ['Independent supported / contradicted / insufficient score','All 112 predictions evaluated; same local model as judge' if benchmark else ('2-question train subset graded; no formal test score' if local else 'Not run; no claimed support rate') ]],[260,223],caption='表11 财务问答交付状态 / Table 11 Financial agent implementation and experiment status')
    if benchmark:
        r.p(f'完整对照于 2026 年 10 月 30 日使用本机 Ollama 的 {benchmark["model"]} 运行，权重元数据为 Qwen3-4B-Thinking-2507、Q4_K_M。train 指 Agent 开发评价，不更新权重。早期 2048 token 配置在训练第 5 题触及生成上限，该次失败与日志保留；修正后两版统一采用原生思考模式、16384 上下文、最多 8192 生成 token、temperature=0、seed=2026，原生 thinking 字段不保存。')
        rows=[]
        for name,s in benchmark['runs'].items():
            rows.append([name,str(s['questions']),str(s['correct_info']),str(s['incorrect_info']),str(s['insufficient_info']),str(s['api_failed']),f'{s["support_percentage"]:.2f}%'])
        r.table(['Variant / split','N','Support','Contradict','Insuff.','API fail','Support %'],rows,[125,30,60,70,60,60,78],caption='表11a 完整独立自动评分 / Table 11a Full automatic support evaluation')
        rows=[]
        for name,s in benchmark['runs'].items():
            rows.append([name,f'{s["elapsed_seconds"]:.2f}',str(s['usage']['total_tokens']),str(s['tool_calls']),str(s.get('abstentions',0))])
        r.table(['Variant / split','Answer seconds','Total tokens','Tool calls','Abstentions'],rows,[125,100,105,80,73],caption='表11b 真实作答成本与未完成题 / Table 11b Actual answering costs and abstentions')
        base=benchmark['runs']['baseline_test'];improved=benchmark['runs']['improved_test']
        change=improved['support_percentage']-base['support_percentage']
        r.p(f'正式 test 的基础版自动支持率为 {base["support_percentage"]:.2f}%，改进版为 {improved["support_percentage"]:.2f}%，差值为 {change:+.2f} 个百分点。该比较反映本次固定模型和题集下的结果，不保证固定 memory 和指标别名在其他模型或数据上有同样作用。共 {sum(v.get("abstentions",0) for v in benchmark["runs"].values())} 题因模型空输出而明确拒答，拒答纳入总题数分母，失败不人工补答。')
        r.p('本次基础版测试结果更好；改进版在训练集上的提升未延续到测试集。改进版的两道空输出被系统明确记录为拒答，均判为信息不足；这解释部分支持率损失，但不能仅凭本次小样本把全部变化归因于 memory。支持、矛盾、信息不足互斥，拒答是信息不足中的一部分，不额外增加题数。')
        r.p('检查器采用同一本地 4B 模型、JSON 输出、最多 2048 token，独立进程调用未修改的原始评测程序；只对传输格式进行适配。作答与评分使用同一模型会引入相关错误和偏好，自动支持率不能视为独立验证的准确率。评分 token 与耗时、逐公司支持率、逐题结果保存在 benchmark_result.json 及原始评分文件。','small')
    elif local:
        summary=local['summary']
        r.p(f'随后接入本机 Ollama {local["ollama_version"]} 的 {local["model"]}，使用原生 /api/chat、16384 上下文、最多 2048 输出 token、temperature=0、seed=2026、think=false。真实计算工具检查及前两道 train 题已完成，两题共调用工具 {summary["tool_calls"]} 次，耗时 {summary["elapsed_seconds"]:.2f} 秒，总 token 用量 {summary["usage"].get("total_tokens",0)}。每轮模型用量和实际工具结果保存在 JSONL。此为接入测试，不能解释为正确率或完整财务基准实验。')
        if local.get('independent_train_subset_grading'):
            j=local['train_subset_judgment']
            r.p(f'独立进程调用未修改的原始评测程序，对该训练子集的 {j["expected_questions"]} 题评分，{j["correct_info"]} 题被检查器判为支持，API 失败 {j["api_failed"]}。原生 JSON 输出桥接器只处理传输和格式，不修改评分提示或答案。仅两题且检查器仍为同一本地 4B 模型，结论有明显样本与模型局限，不可外推正式测试准确率。','small')
    else:
        r.p('用户明确选择先完成系统、稍后提供模型运行配置，因此当前不生成 train/test 空答案或伪造工具日志，也不宣称完整财务实验已结束。模型推理和检查器调用的 token、耗时、支持率均尚未产生；本地工具检查文件不是正式逐题模型日志。')
    r.h('7.4 正式实验隔离与复现' if benchmark else '7.4 待配置后的正式实验流程',2)
    r.p('完整实验入口为 run_finance_benchmark.py。先完成两版各 37 道 train，再固定代码、工具、prompt、初始 memory、模型配置与准备产物，记录 SHA256。两版正式 test 均逐题新建会话，从同一初始状态开始；四个预测批次全部保存后才运行独立评分。完整实验清单、冻结清单、预测、真实工具日志和评分分别保存。评分后不改写系统或首次预测。' if benchmark else '先配置 FINANCEQA_BASE_URL、FINANCEQA_MODEL 和本地环境变量密钥，运行少量 train 调试，再在完整 37 题上比较两版。固定代码、工具、prompt、初始 memory 和准备产物后运行 freeze，记录 SHA256；每个正式 test 问题均从同一初始状态开始。先保存全批 19 题预测，再用独立进程执行原 evaluate.py，保留首次结果。')
    r.p('完整预测为仅含 question_id、answer 的 JSON 数组。真实调用日志另存工具名、参数、返回结果、错误状态和耗时，运行摘要汇总模型名和 token 用量，不要求也不记录模型隐藏思维链。API 网络失败会停止正式批次并保存失败记录，不能用人工答案补齐。查看 test 评分后产生的探索必须另行标注，不得改写首次正式结果。')
    r.p('财务数据缺少完整 start_date，年度流量识别存在真实限制；FTS 检索也可能遗漏同义表达和复杂财务表格。系统提供来源追溯和明确“不足以判断”的回答路径。'+('本次支持率受小模型的证据检索、期间识别和评分能力共同限制，后续改进须作为新实验记录，保留本次首次正式测试结果。' if benchmark else '最终质量仍需在配置模型后通过 train 实验及独立 test 评分检验。'))
    r.page()

    r.h('8 复现说明、成本与结果校验')
    env=json.loads((EXP/'environment.json').read_text('utf-8'))
    r.p('复现入口为 run_experiments.py；单项可用 --task 选择。verify_results.py 从导出的逐样本预测独立复算聚类、异常检测和回归指标，并检查时间目标对齐、窗口维数、校准公式和财务数据库未修改。README 给出完整环境、命令、财务后续运行与独立评分方法。')
    r.table(['Component','Version'],[[k,v] for k,v in env['packages'].items()],[240,243],caption='表12 实际实验依赖版本 / Table 12 Actual runtime package versions')
    r.table(['Experiment','Elapsed seconds'],[[name,f(results[name]['elapsed_seconds'],2)] for name in ['cluster','image','weather','thyroid']],[300,183],caption='表13 本次运行墙钟耗时 / Table 13 Wall-clock experiment time')
    r.p('耗时包括该任务特征读取/提取、训练、评价、图表和结果导出；首次运行是否命中特征缓存会影响耗时。软件安装时间不计入实验。四项必做实验不依赖 GPU 或预训练权重；本地财务模型成本在接入记录中另报。结果中的耗时并非严格硬件性能基准。')
    r.h('8.1 提交材料与小组信息',2)
    r.p(f'代码仓库链接：{config["repository_url"]}。小组成员为 {authors}。三人贡献比例均为 1/3，合计 100%，任务明细另附《小组分工明细表》。')
    r.p('课程提交内容为报告 PDF、代码仓库链接和分工说明 PDF。压缩包名应按“学号1_姓名1_学号2_姓名2_学号3_姓名3_数据挖掘导论2026课程大作业”填写。截止日期为 2026 年 12 月 27 日 23:59（北京时间）。本地生成材料不代表已向课程平台提交或已发布远程代码仓库。')
    r.page()

    r.h('9 讨论与结论')
    r.p(f'四项必做实验均已实际运行。聚类主模型 {c["primary"]} 的 ARI 为 {f(cm["ari"])}，天气预测主模型 {w["primary"]} 的测试 RMSE 为 {f(wm["rmse"],3)} ppm，疾病正常样本学习主模型的 AUROC 为 {f(tm["roc_auc"])}。工业图像检测同时给出排序指标与验证阈值下的精确率、召回率，避免只看单一指标。')
    r.p('跨模态拓展展示“模态特征适配+正常参考距离+独立校准”的统一接口，说明评分和判定可共享而语义表示仍需按模态设计。财务问答拓展完成可复用模型工具循环和本地数据适配。'+local_cn+'当前验证范围限制了对该拓展整体答题效果的结论。')
    r.p('本文限制包括：手工视觉特征对细微局部缺陷的敏感度有限；单次数据划分无法提供充分的泛化方差估计；气象序列存在季节和突变风险；正常样本校准依赖分布条件；疾病匿名指标无法支持临床机理解释；财务检索与期间识别'+('及同模型自动评分仍有能力限制。' if benchmark else '仍需真实模型实验验证。')+'未来改进应在固定的开发协议内完成，并保留正式测试结果的独立性。')
    r.h('参考文献')
    refs=[
        '[1] 课程提供材料. 数据挖掘导论2026大作业说明及数据集, 2026.',
        '[2] Lloyd S P. Least Squares Quantization in PCM. IEEE Transactions on Information Theory, 1982, 28(2): 129-137.',
        '[3] Dalal N, Triggs B. Histograms of Oriented Gradients for Human Detection. CVPR, 2005.',
        '[4] Cortes C, Vapnik V. Support-Vector Networks. Machine Learning, 1995, 20: 273-297.',
        '[5] Breunig M M, Kriegel H P, Ng R T, Sander J. LOF: Identifying Density-Based Local Outliers. SIGMOD, 2000.',
        '[6] Liu F T, Ting K M, Zhou Z H. Isolation Forest. ICDM, 2008.',
        '[7] Vovk V, Gammerman A, Shafer G. Algorithmic Learning in a Random World. Springer, 2005.',
        '[8] FinanceQA 课程数据包. TASK.md, schema.md, business_rules.md, 本地九份公司年报及财务数据库.'
    ]
    for ref in refs:r.p(ref,'small')
    return r


def contributions(config):
    r=Report();r.p('数据挖掘导论 2026 小组分工明细表','title')
    equal=config.get('contribution_split')=='equal_thirds'
    r.p('三人均分任务版本。请填写姓名、学号和确认信息，并在提交前由三位组员核对任务。' if equal else '请按实际贡献填写。当前未提供成员资料的字段保留待填写，不能作为最终已签署分工表。')
    r.table(['姓名','学号','贡献比例','实际承担工作'],[[m['name'],m['student_id'],
        '1/3（约33.33%）' if equal else ('待填写' if m['percentage'] is None else f'{m["percentage"]}%'),m['work']] for m in config['members']],[65,95,100,223])
    percentages=[m['percentage'] for m in config['members']]
    if equal:r.p('贡献比例：每人 1/3，三人合计 100%。33.33% 为近似显示，精确比例按 1/3 计算。')
    elif all(v is not None for v in percentages):
        total=sum(percentages);r.p(f'贡献比例合计：{total}%'+('（符合 100% 要求）' if abs(total-100)<1e-6 else '（请修正为 100%）'))
    else:r.p('贡献比例合计：待填写，正式提交前须合计为 100%。')
    r.p('建议据实覆盖数据检查、特征处理、四项算法实现、两项拓展、实验运行、结果核验、报告撰写及代码整理；不得将未实际承担的工作登记为个人贡献。')
    r.p(f'代码仓库：{config["repository_url"]}')
    r.p('组员确认：________________  ________________  ________________')
    r.p('日期：________________')
    return r


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--font-dir',type=Path,default=Path('C:/Windows/Fonts'))
    args=parser.parse_args();configure_fonts(args.font_dir);OUT.mkdir(parents=True,exist_ok=True)
    results=json.loads((EXP/'results.json').read_text('utf-8'));config=json.loads((ROOT/'submission_config.json').read_text('utf-8'))
    report=make_report(results,config);report.save(OUT/'数据挖掘导论2026_实验报告.pdf')
    (OUT/'实验报告_可编辑.md').write_text('\n'.join(report.md),encoding='utf-8')
    sheet=contributions(config);sheet.save(OUT/'小组分工说明_待填写.pdf')
    print('Report and contribution PDFs generated in',OUT)


if __name__=='__main__':main()
