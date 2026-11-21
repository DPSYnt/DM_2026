"""Run and preserve the full FinanceQA comparison without using grading feedback.

Train here means Agent development/evaluation, not weight training. All answering
batches finish before the separate evaluator is allowed to access references.
An interrupted/failed batch stops the pipeline and remains available for audit.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-train', type=Path,
                        help='Reuse a completed or currently running full baseline train batch')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = ROOT / 'output/financeqa/benchmarks' / stamp
    directory.mkdir(parents=True, exist_ok=False)
    settings = json.loads((ROOT / 'finance_agent/local_model.json').read_text('utf-8'))
    state = dict(created_utc=stamp, status='running', model=settings['model'],
                 config='finance_agent/local_model.json', runs={}, evaluations={}, stages=[],
                 protocol='All four prediction batches finish before independent grading; no feedback adaptation.')
    manifest = directory / 'benchmark.json'
    print(f'Benchmark manifest: {manifest}', flush=True)

    def execute(label, arguments):
        entry = dict(stage=label, status='running', started_utc=datetime.now(timezone.utc).isoformat())
        state['stages'].append(entry)
        save(manifest, state)
        run_directory = None
        started = time.perf_counter()
        print(f'\nStarting {label}', flush=True)
        with (directory / f'{label}.log').open('w', encoding='utf-8') as stream:
            process = subprocess.Popen([sys.executable, '-u', '-X', 'utf8', *arguments],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding='utf-8', errors='replace')
            try:
                for line in process.stdout:
                    stream.write(line)
                    stream.flush()
                    print(line, end='', flush=True)
                    if line.startswith('Run directory: '):
                        run_directory = line.removeprefix('Run directory: ').strip()
                        entry['run_directory'] = run_directory
                        save(manifest, state)
                code = process.wait()
            except BaseException:
                process.terminate()
                process.wait()
                raise
        entry.update(status='completed' if code == 0 else 'failed', returncode=code,
                     elapsed_seconds=time.perf_counter()-started)
        save(manifest, state)
        if code:
            raise RuntimeError(f'{label} failed (exit {code}); see {directory / (label + ".log")}')
        return run_directory

    try:
        if args.baseline_train:
            previous = args.baseline_train.resolve()
            config = json.loads((previous / 'config.json').read_text('utf-8'))
            if config['split'] != 'train' or config['mode'] != 'baseline' or config['question_count'] != 37:
                raise ValueError('Expected a full 37-question baseline train run')
            print(f'Waiting for baseline train: {previous}', flush=True)
            started = time.perf_counter()
            while not (previous / 'summary.json').exists():
                if (previous / 'failure.json').exists():
                    raise RuntimeError(f'Baseline train failed: {previous / "failure.json"}')
                if time.perf_counter()-started > 4*60*60:
                    raise TimeoutError('Baseline train did not complete within four hours')
                time.sleep(5)
            state['runs']['baseline_train'] = str(previous)
            state['stages'].append(dict(stage='baseline_train', status='completed', reused_run=True))
        else:
            state['runs']['baseline_train'] = execute('baseline_train',
                ['-m', 'finance_agent.agent', 'run', '--split', 'train', '--mode', 'baseline'])
        save(manifest, state)
        state['runs']['improved_train'] = execute('improved_train',
            ['-m', 'finance_agent.agent', 'run', '--split', 'train', '--mode', 'improved'])
        frozen = directory / 'frozen.json'
        execute('freeze', ['-m', 'finance_agent.agent', 'freeze', '--freeze-manifest', str(frozen)])
        state['freeze_manifest'] = str(frozen)
        for mode in ('baseline', 'improved'):
            label = f'{mode}_test'
            state['runs'][label] = execute(label, ['-m', 'finance_agent.agent', 'run',
                '--split', 'test', '--mode', mode, '--freeze-manifest', str(frozen)])
        # Reference answers are accessed only by these independent subprocesses.
        for label, run_path in state['runs'].items():
            split = label.rsplit('_', 1)[1]
            prediction = str(Path(run_path) / 'predictions.json')
            format_path = directory / f'{label}-format.json'
            execute(f'{label}_format', ['FinanceQA/FinanceQA/evaluation_only/evaluate.py',
                '--split', split, '--predictions', prediction, '--output', str(format_path), '--check-only'])
            report = directory / f'{label}-judge.json'
            execute(f'{label}_judge', ['-m', 'finance_agent.evaluate_ollama', '--split', split,
                '--predictions', prediction, '--output', str(report)])
            state['evaluations'][label] = str(report)
            save(manifest, state)
        state['status'] = 'completed'
    except BaseException as exc:
        state.update(status='failed', error=f'{type(exc).__name__}: {exc}')
        save(manifest, state)
        raise
    finally:
        save(manifest, state)
    print(f'Completed full benchmark: {manifest}', flush=True)


if __name__ == '__main__':
    main()
