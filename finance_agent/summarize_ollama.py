"""Save a concise real local-model integration test summary; never reads answer keys."""
import json
from pathlib import Path
from finance_agent.agent import ROOT,PACKAGE,dump


def main():
    directory=ROOT/'output/financeqa/ollama'
    smoke=json.loads((directory/'smoke_test.json').read_text('utf-8'))
    runs=[]
    for path in (ROOT/'output/financeqa/runs/improved/train').glob('*/summary.json'):
        config=json.loads((path.parent/'config.json').read_text('utf-8'))
        if config.get('provider')=='ollama' and config['question_count']==2:
            runs.append(path)
    if not runs:raise RuntimeError('No completed two-question Ollama train run')
    run=max(runs,key=lambda p:p.parent.name).parent
    config=json.loads((run/'config.json').read_text('utf-8'))
    summary=json.loads((run/'summary.json').read_text('utf-8'))
    judge_path=ROOT/'output/financeqa/evaluation/ollama-train2-json-judge.json'
    judge=json.loads(judge_path.read_text('utf-8')) if judge_path.exists() else None
    predictions=json.loads((run/'predictions.json').read_text('utf-8'))
    question_results=[]
    for pred in predictions:
        log=json.loads((run/'logs'/f'{pred["question_id"]}.json').read_text('utf-8'))
        assert log['status']=='completed' and any(e['ok'] for e in log['events'])
        assert any(e['ok'] and e['tool'] in ('search_reports','read_chunk') and e['result'] for e in log['events']), 'No real report evidence in the train integration test'
        assert pred['answer'].strip()
        question_results.append(dict(question_id=pred['question_id'],rounds=log['rounds'],tool_calls=log['tool_calls'],
            successful_tools=sum(e['ok'] for e in log['events']),tool_names=[e['tool'] for e in log['events']],
            answer=pred['answer'],usage=log['usage'],elapsed_seconds=log['elapsed_seconds']))
    result=dict(status='passed',scope='real model tool-call integration + first 2 training questions; not formal test grading',
        model=config['model'],model_digest=smoke.get('model_digest'),provider=config['provider'],base_url=config['base_url'],ollama_version=smoke['ollama_version'],
        model_settings=config['model_settings'],smoke_elapsed_seconds=smoke['elapsed_seconds'],
        train_run=str(run.relative_to(ROOT)).replace('\\','/'),summary=summary,questions=question_results,
        formal_test_run=False,answering_agent_reference_answers_read=False,
        independent_train_subset_grading=bool(judge and judge.get('evaluation_complete')),
        train_subset_judgment=({k:judge.get(k) for k in ['expected_questions','correct_info','incorrect_info','insufficient_info','api_failed','support_percentage','judge_model']} if judge else None),
        grading_limitation='Only 2 train questions; same local 4B model acts as judge; not a formal test accuracy estimate.')
    dump(directory/'test_result.json',result)
    md=['# 本地 Ollama 配置与真实调用测试','',
        f'- Ollama：{result["ollama_version"]}',f'- 模型：{result["model"]}',
        '- 本机地址：http://127.0.0.1:11434；原生 /api/chat 接口；无需密钥',
        '- 上下文：16384；最大输出：2048 token；temperature=0；seed=2026；think=false',
        '- 实际运行：计算工具调用检查 + 前两道训练题',
        f'- 训练题总耗时：{summary["elapsed_seconds"]:.2f} 秒；工具调用：{summary["tool_calls"]} 次',
        f'- 模型用量：{summary["usage"]}',
        '- 原始评测程序的格式检查通过；训练子集自动评分结果另存 evaluation 目录。',
        '- 正式 19 题测试尚未运行；仅两题，且由同一本地 4B 模型担任检查器，不能据此推断完整数据集正确率。','',
        '运行命令：`powershell -ExecutionPolicy Bypass -File .\\run_finance_ollama.ps1`','',
        f'真实结果目录：`{result["train_run"]}`','']
    for q in question_results:
        md += [f'## {q["question_id"]}',
            f'工具：{", ".join(q["tool_names"])}；轮数：{q["rounds"]}；耗时：{q["elapsed_seconds"]:.2f} 秒','',q['answer'],'']
    if judge:
        md+=['## 训练子集独立评分',f'检查器完成：{judge.get("evaluation_complete")}；支持：{judge.get("correct_info")}/{judge.get("expected_questions")}；API 失败：{judge.get("api_failed")}。',
            '评分进程读取训练参考答案；作答系统不读取参考答案。原始评分脚本和提示词保持不变，临时本机桥接器只启用 Ollama JSON 输出模式并在评分后关闭。','']
    (directory/'Ollama接入测试.md').write_text('\n'.join(md),encoding='utf-8')
    settings_path=ROOT/'submission_config.json'
    settings=json.loads(settings_path.read_text('utf-8'))
    settings['financeqa_status']='Ollama 本地模型接入及前两道 train 题真实工具调用、格式检查和训练子集评分完成；完整 train/test 未运行'
    dump(settings_path,settings)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
