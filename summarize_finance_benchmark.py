"""Verify completed FinanceQA batches and summarize independent evaluation files."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent


def load(path):
    return json.loads(Path(path).read_text('utf-8'))


def main():
    manifest = Path(sys.argv[1]).resolve()
    benchmark = load(manifest)
    assert benchmark['status'] == 'completed', 'The benchmark has not completed'
    frozen = load(benchmark['freeze_manifest'])
    for filename, expected in frozen['files'].items():
        assert hashlib.sha256(Path(filename).read_bytes()).hexdigest() == expected, filename
    result = dict(manifest=str(manifest), status='completed', model=benchmark['model'],
        protocol=benchmark['protocol'], freeze_manifest=benchmark['freeze_manifest'],
        weight_training=False, judge_limitation='The same local 4B model answers and judges; automatic support is not independently established accuracy.',
        verification='Exact IDs and prediction schema, complete logs, token and cost totals, identical frozen answering snapshots verified.', runs={})
    rows = []
    for label, directory in benchmark['runs'].items():
        directory = Path(directory)
        split = label.rsplit('_', 1)[1]
        expected = load(ROOT / 'FinanceQA/FinanceQA/agent_workspace' / split / 'questions.json')
        predictions = load(directory / 'predictions.json')
        config = load(directory / 'config.json')
        summary = load(directory / 'summary.json')
        assert config['snapshot'] == frozen['files'], f'Snapshot differs: {label}'
        assert [p['question_id'] for p in predictions] == [q['question_id'] for q in expected]
        assert all(set(p) == {'question_id', 'answer'} and isinstance(p['answer'], str) and p['answer'].strip() for p in predictions)
        logs = [load(directory / 'logs' / f'{p["question_id"]}.json') for p in predictions]
        usage = Counter()
        tool_names = Counter()
        errors = Counter()
        for log in logs:
            usage.update(log['usage'])
            for event in log['events']:
                tool_names[event['tool']] += 1
                if not event['ok']:
                    errors[event['tool']] += 1
        assert dict(usage) == summary['usage']
        assert sum(log['tool_calls'] for log in logs) == summary['tool_calls']
        assert abs(sum(log['elapsed_seconds'] for log in logs)-summary['elapsed_seconds']) < 0.01
        assert summary['questions'] == len(expected)
        judgment = load(benchmark['evaluations'][label])
        assert judgment['expected_questions'] == len(expected)
        assert judgment['missing_predictions'] == judgment['empty_answers'] == 0
        assert judgment['model_calls'] == len(expected)
        transport_path = Path(benchmark['evaluations'][label]).with_suffix('.transport.json')
        transport = load(transport_path)
        transport_usage = {key: sum(call.get(key, 0) or 0 for call in transport['calls'])
                           for key in ('prompt_tokens', 'completion_tokens')}
        row = dict(run_directory=str(directory), predictions=str(directory / 'predictions.json'),
            evaluation=benchmark['evaluations'][label], **summary,
            tool_names=dict(tool_names), tool_errors=dict(errors),
            mean_seconds=summary['elapsed_seconds']/len(expected),
            prediction_records=len(predictions),
            correct_info=judgment['correct_info'], incorrect_info=judgment['incorrect_info'],
            insufficient_info=judgment['insufficient_info'], api_failed=judgment['api_failed'],
            evaluation_complete=judgment['evaluation_complete'],
            support_percentage=judgment['support_percentage'],
            average_support_percentage=judgment['average_support_percentage'],
            per_company=judgment['per_company'],
            judge_usage=transport_usage,
            judge_seconds=sum(c['elapsed_seconds'] for c in transport['calls']))
        result['runs'][label] = row
        rows.append(f'| {label} | {len(expected)} | {row["correct_info"]} | {row["incorrect_info"]} | {row["insufficient_info"]} | {row["api_failed"]} | {row["support_percentage"]:.2f}% | {summary["elapsed_seconds"]:.2f} | {summary["usage"]["total_tokens"]:,} | {summary["tool_calls"]} | {summary.get("abstentions",0)} |')
    result['all_evaluations_complete'] = all(row['evaluation_complete'] for row in result['runs'].values())
    result['totals'] = dict(prediction_records=sum(row['questions'] for row in result['runs'].values()),
        model_answers=sum(row['model_answers'] for row in result['runs'].values()),
        abstentions=sum(row['abstentions'] for row in result['runs'].values()),
        answering_tokens=sum(row['usage']['total_tokens'] for row in result['runs'].values()),
        answering_seconds=sum(row['elapsed_seconds'] for row in result['runs'].values()),
        tool_calls=sum(row['tool_calls'] for row in result['runs'].values()),
        judge_tokens=sum(sum(row['judge_usage'].values()) for row in result['runs'].values()),
        judge_seconds=sum(row['judge_seconds'] for row in result['runs'].values()))
    train_change=result['runs']['improved_train']['support_percentage']-result['runs']['baseline_train']['support_percentage']
    test_change=result['runs']['improved_test']['support_percentage']-result['runs']['baseline_test']['support_percentage']
    lines = ['# FinanceQA 完整训练与测试结果', '',
        f'本实验使用本地 Ollama 的 {benchmark["model"]}（Q4_K_M，Thinking-2507）。train 为 Agent 开发与评价，不更新模型权重。', '',
        '基础版与改进版均完成 37 道 train 和 19 道 test；所有预测批次保存后，独立进程才调用原始评分程序。两版共用冻结的作答代码、模型配置和数据，每题重新建立会话。', '',
        '| 批次 | 题数 | 支持 | 矛盾 | 信息不足 | 评分 API 失败 | 自动支持率 | 作答秒数 | 作答总 tokens | 工具调用 | 系统拒答 |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |', *rows, '',
        f'合计 {result["totals"]["model_answers"]} 条模型回答、{result["totals"]["abstentions"]} 条系统拒答，作答工具调用 {result["totals"]["tool_calls"]} 次；作答 token {result["totals"]["answering_tokens"]:,}，合计 {result["totals"]["answering_seconds"]/60:.2f} 分钟。评分 token {result["totals"]["judge_tokens"]:,}，合计 {result["totals"]["judge_seconds"]/60:.2f} 分钟。', '',
        f'改进版训练支持率变化 {train_change:+.2f} 个百分点，测试变化 {test_change:+.2f} 个百分点；本次测试基础版结果更好。改进版有两题空输出并明确拒答，但不能仅凭单次小样本把全部变化归因于 memory。测试后未调整作答系统或补写答案。', '',
        '“支持率”使用全部题数为分母；检查器按参考答案判定。检查器与作答器使用同一个本地 4B 模型，其能力和偏好会影响评分，不能将这些自动评分直接视为独立验证的正确率。', '',
        '两版差异仅为固定通用财务 memory 与指标别名；工具、temperature=0、seed=2026、16384 上下文、8192 最大生成（含思考）、10 轮和 20 次工具调用预算一致。原生 thinking 字段不落盘。检查器固定使用 JSON 模式、最多 2048 token，与作答预算分别记录。', '',
        '触及轮数、工具数、生成预算或空输出时，保存真实失败日志，并输出明确标为 system-recorded abstention 的拒答；它不冒充模型回答，仍纳入全部题数与独立评分分母。API 服务失败会中止批次。', '',
        '失败的早期开发运行保留在原目录，未覆盖。测试评分不回流至方法、提示词、memory 或预测。', '',
        f'实验清单：`{manifest.relative_to(ROOT).as_posix()}`', '',
        '## 结果文件', '']
    for label, row in result['runs'].items():
        lines.extend([f'- {label} 预测：`{Path(row["predictions"]).relative_to(ROOT).as_posix()}`',
                      f'- {label} 评分：`{Path(row["evaluation"]).relative_to(ROOT).as_posix()}`'])
    target = ROOT / 'output/financeqa/benchmark_result.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (target.parent / '完整训练与测试结果.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps({key: {k: row[k] for k in ('questions', 'correct_info', 'incorrect_info', 'insufficient_info', 'api_failed', 'support_percentage')}
                      for key, row in result['runs'].items()}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
