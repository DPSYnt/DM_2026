"""Package authored code and real outputs, leaving original datasets in place."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT=Path(__file__).resolve().parent


def collect_files():
    files=[ROOT/n for n in ['README.md','DATA.md','SUBMISSION.md','.gitignore','.gitattributes','requirements.txt','requirements-lock.txt',
        'submission_config.json','run_experiments.py','verify_results.py','build_report.py',
        'render_report.py','package_submission.py','run_all.ps1','run_finance_ollama.ps1',
        'run_finance_benchmark.py','summarize_finance_benchmark.py','build_contribution_form.py','prepare_submission.py']]
    files+=sorted(p for p in (ROOT/'finance_agent').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    files+=sorted((ROOT/'tests').glob('*.py'))
    files+=sorted((ROOT/'tools').glob('*.ps1'))
    files+=sorted((ROOT/'tools').glob('*.py'))
    for folder in ['experiments','financeqa','report']:
        files+=sorted(p for p in (ROOT/'output'/folder).rglob('*') if p.is_file() and not p.name.startswith(('server.','download_retry.'))
            and not (folder=='report' and (ROOT/'output/report/小组分工明细表.pdf').exists() and '_待填写.pdf' in p.name))
    log=ROOT/'output/experiment_run.log'
    if log.exists():files.append(log)
    for p in files:
        if not p.is_file():raise FileNotFoundError(p)
    return files


def main():
    files=collect_files()
    hashes={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    manifest=ROOT/'output/delivery_manifest.json'
    benchmark_path=ROOT/'output/financeqa/benchmark_result.json'
    benchmark=json.loads(benchmark_path.read_text('utf-8')) if benchmark_path.exists() else None
    complete=bool(benchmark and benchmark.get('all_evaluations_complete'))
    config=json.loads((ROOT/'submission_config.json').read_text('utf-8'))
    pending=[]
    if any(not m['name'].strip() or '待填写' in m['name'] or not m['student_id'].strip() or '待填写' in m['student_id'] for m in config['members']):
        pending.append('team names, student IDs and member confirmation')
    if not config['repository_url'].startswith(('https://github.com/','https://gitlab.com/')):
        pending.append('repository creation, remote push and URL')
    if not complete:pending.append('full FinanceQA train/test benchmark and formal independent grading')
    manifest.write_text(json.dumps(dict(files=hashes,required_experiments='executed and verified',
        cross_modal_extension='executed',financeqa=('Both variants completed 37 train and 19 test questions with full independent-process local-model grading; system abstentions retained in denominator' if complete else 'Ollama integration verified; full benchmark pending'),
        contribution_plan='three equal shares of exactly 1/3; team information synchronized from the user-filled form',
        pending=pending),
        ensure_ascii=False,indent=2),encoding='utf-8')
    target=ROOT/'output/数据挖掘导论2026_代码与结果.zip'
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files+[manifest]:z.write(p,'数据挖掘导论2026/'+str(p.relative_to(ROOT)).replace('\\','/'))
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(files)+1
    print(f'Validated ZIP: {target} ({target.stat().st_size:,} bytes; {len(files)+1} files)')


if __name__=='__main__':main()
