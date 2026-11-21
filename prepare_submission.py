"""Prepare repository upload files and a course submission draft without publishing."""
from __future__ import annotations

import hashlib
import argparse
import os
import json
from pathlib import Path
import re
import shutil
import zipfile
import subprocess

from package_submission import ROOT, collect_files, main as package_full


def archive(target, files, prefix):
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path, relative in files:
            output.write(path, prefix + '/' + relative)
    with zipfile.ZipFile(target) as output:
        assert output.testzip() is None
        assert len(output.namelist()) == len(files)
        assert all(not name.endswith(('.exe', '.key', '.pem')) for name in output.namelist())
    print(f'Validated {target.name}: {len(files)} files, {target.stat().st_size:,} bytes')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--final',action='store_true',help='Require complete team information and package only the three required deliverables')
    parser.add_argument('--verify-remote',action='store_true',help='Confirm origin/main matches the local committed version after pushing')
    args=parser.parse_args()
    config = json.loads((ROOT / 'submission_config.json').read_text('utf-8'))
    report = ROOT / 'output/report'
    form_pdf = report / ('小组分工明细表.pdf' if args.final else '小组分工明细表_三人均分_待填写.pdf')
    assert form_pdf.exists(), 'Generate or export the contribution PDF first'
    url=config['repository_url']
    complete=all(m['name'].strip() and '待填写' not in m['name'] and m['student_id'].strip() and '待填写' not in m['student_id'] for m in config['members'])
    if args.final:
        if not complete or not url.startswith(('https://github.com/','https://gitlab.com/')):
            raise ValueError('Final submission requires actual member identities and repository URL')
        import pymupdf
        for source in (form_pdf,report/'数据挖掘导论2026_实验报告.pdf'):
            with pymupdf.open(source) as pdf:text=''.join(page.get_text() for page in pdf)
            assert all(m['name'] in text and m['student_id'] in text for m in config['members']),source
            assert url in text.replace('\n',''),source
            assert not any(marker in text for marker in ('待填写','点击填写','待配置')),source
    package_full()
    files = collect_files() + [ROOT / 'output/delivery_manifest.json']
    assert all(path.stat().st_size < 100 * 1024 * 1024 for path in files), 'GitHub individual file size limit'
    repository_zip = ROOT / 'output/dm-2026-repository-ready.zip'
    archive(repository_zip, [(path, path.relative_to(ROOT).as_posix()) for path in files], 'dm-2026-coursework')
    directory = ROOT / ('output/final-submission/数据挖掘导论2026大作业' if args.final else 'output/submission')
    directory.mkdir(parents=True, exist_ok=True)
    names = [
        ('数据挖掘导论2026_实验报告.pdf', '01_实验报告.pdf'),
        ('小组分工明细表_三人均分_待填写.pdf', '02_小组分工明细表_待填写.pdf'),
        ('小组分工明细表_三人均分_可填写.docx', '02_小组分工明细表_可填写.docx'),
    ]
    if args.final:
        names=[('数据挖掘导论2026_实验报告.pdf','实验报告.pdf'),('小组分工明细表.pdf','小组分工明细表.pdf')]
    for source, destination in names:
        shutil.copy2(report / source, directory / destination)
    url = config['repository_url']
    complete = all(m['name'].strip() and '待填写' not in m['name'] and m['student_id'].strip() and '待填写' not in m['student_id'] for m in config['members'])
    instructions = (
        '# 数据挖掘导论2026课程大作业\n\n'
        f'代码仓库链接：{url}\n\n'
        '本目录包含报告 PDF、小组分工说明 PDF，以及分工表的可填写 Word 源文件。\n\n'
        '成员姓名、学号与确认信息填写后，将 Word 分工表导出为最终 PDF；报告封面需在 submission_config.json 中同步填写姓名、学号后重新生成。\n\n'
        '分工按三人均分，每人精确为 1/3，总计 100%。\n\n'
        '源码及完整实验结果位于代码仓库待上传包 dm-2026-repository-ready.zip；安装 Git 后由用户配置 GitHub 远程连接。当前仅准备文件，尚未创建远程仓库或上传课程平台。\n\n'
        '最终压缩包命名：学号1_姓名1_学号2_姓名2_学号3_姓名3_数据挖掘导论2026课程大作业.zip。\n\n'
        '截止时间：2026 年 12 月 27 日 23:59（北京时间）。\n'
    )
    if args.final:
        members='、'.join(f'{m["name"]}（{m["student_id"]}）' for m in config['members'])
        instructions=(f'# 数据挖掘导论2026课程大作业\n\n代码仓库链接：{url}\n\n小组成员：{members}。\n\n'
            '三人贡献比例均为 1/3，合计 100%，具体任务见《小组分工明细表.pdf》。\n\n'
            '## 提交内容\n\n- 实验报告.pdf：四项必做任务、两项拓展的方法、结果和分析。\n'
            '- 小组分工明细表.pdf：成员姓名、学号、贡献比例与具体任务。\n'
            '- README.md：代码仓库链接和复现入口。\n\n'
            '## 环境与运行\n\n建议 Python 3.12，依赖版本记录在仓库 requirements-lock.txt。'
            '原始数据获取及目录要求见仓库 DATA.md；完整操作见仓库根目录 README.md。\n\n'
            '```powershell\npython -m venv .venv\n.venv\\Scripts\\python.exe -m pip install -r requirements-lock.txt\n'
            '.venv\\Scripts\\python.exe -X utf8 run_experiments.py\n.venv\\Scripts\\python.exe -X utf8 verify_results.py\n```\n\n'
            '完整实验结果、逐样本预测、财务问答真实日志与独立评分均已保存在仓库 output/ 目录。'
            '财务问答使用本地 Ollama 的 qwen3:4b；主实验不需要重新调用模型即可查看结果。\n')
    (directory / 'README.md').write_text(instructions, encoding='utf-8')
    stem = '_'.join(part for member in config['members'] for part in (member['student_id'], member['name'])) if complete else '待填写成员信息'
    stem = re.sub(r'[<>:"/\\|?*]', '_', stem)
    course_zip = ROOT / 'output' / f'{stem}_数据挖掘导论2026课程大作业.zip'
    course_files=[directory/destination for _,destination in names]+[directory/'README.md']
    archive(course_zip, [(path,path.name) for path in course_files], '数据挖掘导论2026大作业')
    manifest = dict(status='prepared', published=False, course_uploaded=False,
        repository_archive=repository_zip.name, course_archive=course_zip.name,
        repository_files=len(files), exact_share='1/3 per person',
        repository_url=url,
        submission_directory=str(directory.relative_to(ROOT)),
        final_materials=args.final,
        pending=(['remote push verification','course-platform upload by group leader'] if args.final else ['member names and student IDs', 'member confirmation', 'GitHub remote configuration and push', 'repository URL in README and report']),
        sha256={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in [repository_zip, course_zip]})
    if args.verify_remote:
        git=shutil.which('git') or str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Git/cmd/git.exe')
        head=subprocess.check_output([git,'rev-parse','HEAD'],cwd=ROOT,text=True,timeout=10).strip()
        remote=subprocess.check_output([git,'ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True,timeout=45).split()
        assert remote and remote[0]==head,'The remote main branch does not match local HEAD'
        assert not subprocess.check_output([git,'status','--porcelain'],cwd=ROOT,text=True,timeout=10).strip(),'Uncommitted files remain'
        manifest.update(status='ready',published=True,remote_commit=head,pending=['course-platform upload by group leader'])
    (ROOT / 'output/submission_preparation.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
