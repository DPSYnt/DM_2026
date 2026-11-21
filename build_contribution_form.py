"""Build the editable three-person contribution form from submission_config.json.

Preset: compact_reference_guide; header: memo_masthead.
Named overrides: A4 course form; neutral Chinese headings; compact one-page title;
Song/Hei East Asian fonts; compact form rhythm (11 pt, 1.15, after 4 pt).
"""
from __future__ import annotations

import json
import argparse
from pathlib import Path
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor, Twips

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output/report'


def element(name, **attributes):
    node = OxmlElement(name)
    for key, value in attributes.items():
        node.set(qn('w:' + key), str(value))
    return node


def field(paragraph, tag, label, value='点击填写'):
    control = element('w:sdt')
    properties = element('w:sdtPr')
    properties.append(element('w:alias', val=label))
    properties.append(element('w:tag', val=tag))
    properties.append(element('w:text'))
    content = element('w:sdtContent')
    run = element('w:r')
    run.append(element('w:rPr'))
    text = element('w:t')
    text.text = value
    run.append(text)
    content.append(run)
    control.extend([properties, content])
    paragraph._p.append(control)


def style(document, name, size, before=0, after=6, bold=False, color='000000'):
    result = document.styles[name]
    result.font.name = 'Calibri'
    result.font.size = Pt(size)
    result.font.bold = bold
    result.font.color.rgb = RGBColor.from_string(color)
    result.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), '黑体' if bold else '宋体')
    spacing = result.paragraph_format
    spacing.space_before = Pt(before)
    spacing.space_after = Pt(after)
    spacing.line_spacing = 1.25
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force',action='store_true',help='Explicitly replace an existing editable template')
    args=parser.parse_args()
    destination = OUT / '小组分工明细表_三人均分_可填写.docx'
    if destination.exists() and not args.force:
        raise FileExistsError('The editable form already exists. Preserve user edits; use --force only to replace it deliberately.')
    config = json.loads((ROOT / 'submission_config.json').read_text('utf-8'))
    assert len(config['members']) == 3
    document = Document()
    section = document.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(1)
    section.header_distance = section.footer_distance = Inches(.492)
    style(document, 'Normal', 11)
    style(document, 'Title', 21, after=4, bold=True)
    style(document, 'Subtitle', 10, after=10, color='555555')
    style(document, 'Heading 1', 16, before=18, after=10, bold=True)
    style(document, 'Heading 2', 13, before=14, after=7, bold=True)
    style(document, 'Heading 3', 12, before=10, after=5, bold=True)
    style(document, 'Caption', 9, before=4, after=4, color='555555')
    for name in ('Heading 1', 'Heading 2', 'Heading 3'):
        document.styles[name].paragraph_format.keep_with_next = True
    style(document, 'Header', 8, after=0, color='777777')
    style(document, 'Footer', 8, after=0, color='777777')
    document.styles['Normal'].paragraph_format.space_after = Pt(4)
    document.styles['Normal'].paragraph_format.line_spacing = 1.15
    document.styles['Heading 2'].paragraph_format.space_before = Pt(10)
    document.styles['Heading 2'].paragraph_format.space_after = Pt(5)
    document.styles['Heading 2'].font.size = Pt(12)
    document.styles['Heading 3'].paragraph_format.space_before = Pt(8)
    document.styles['Heading 3'].paragraph_format.space_after = Pt(3)
    document.styles['Heading 3'].font.size = Pt(11)
    document.styles['Subtitle'].font.italic = False
    for border in document.styles.element.xpath('.//w:pBdr'):
        border.getparent().remove(border)
    document.core_properties.title = '数据挖掘导论2026小组分工明细表（三人均分，可填写）'
    document.core_properties.author = ''
    document.core_properties.subject = '每人1/3，姓名、学号、签字和日期待填写'
    section.header.paragraphs[0].text = '数据挖掘导论 2026 · 课程大作业'
    footer = section.footer.paragraphs[0]
    footer.text = '三人均分任务模板  |  填写后导出 PDF 提交'
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    document.add_paragraph('小组分工明细表', 'Title')
    document.add_paragraph('三人均分 · 可填写版本', 'Subtitle')
    paragraph = document.add_paragraph()
    paragraph.add_run('小组 / 班级：')
    field(paragraph, 'GROUP_CLASS', '小组或班级', '点击填写小组或班级')
    paragraph = document.add_paragraph()
    paragraph.add_run('代码仓库：')
    url = config['repository_url']
    if url.startswith(('https://github.com/', 'https://gitlab.com/')):
        paragraph.add_run(url)
    else:
        field(paragraph, 'REPOSITORY_URL', '代码仓库链接', '点击填写 GitHub / GitLab 仓库链接')
    document.add_paragraph('每人承担 1/3，总计 100%；约 33.33% 仅为显示近似值，精确比例按 1/3 计算。')

    usable = section.page_width.twips - section.left_margin.twips - section.right_margin.twips
    widths = [700, 2000, 2800, usable - 5500]
    table = document.add_table(rows=4, cols=4)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    properties = table._tbl.tblPr
    width = properties.find(qn('w:tblW'))
    width.set(qn('w:type'), 'dxa')
    width.set(qn('w:w'), str(usable))
    properties.append(element('w:tblInd', w=120, type='dxa'))
    margins = element('w:tblCellMar')
    for side, value in [('top', 100), ('bottom', 100), ('start', 120), ('end', 120)]:
        margins.append(element('w:' + side, w=value, type='dxa'))
    properties.append(margins)
    borders = element('w:tblBorders')
    for side in ('top', 'bottom', 'left', 'right', 'insideH', 'insideV'):
        borders.append(element('w:' + side, val='single', sz=4, color='BCC5D0'))
    properties.append(borders)
    for column, size in zip(table.columns, widths):
        column.width = Twips(size)
    for row in table.rows:
        row._tr.get_or_add_trPr().append(element('w:cantSplit'))
        for cell, size in zip(row.cells, widths):
            cell.width = Twips(size)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.25
    table.rows[0]._tr.get_or_add_trPr().append(element('w:tblHeader'))
    for cell, label in zip(table.rows[0].cells, ('成员', '姓名', '学号', '贡献比例')):
        run = cell.paragraphs[0].add_run(label)
        run.bold = True
        cell._tc.get_or_add_tcPr().append(element('w:shd', fill='E8EEF5'))
    for index, member in enumerate(config['members'], 1):
        cells = table.rows[index].cells
        cells[0].text = str(index)
        field(cells[1].paragraphs[0], f'MEMBER_{index}_NAME', f'组员{index}姓名', '点击填写姓名')
        field(cells[2].paragraphs[0], f'MEMBER_{index}_ID', f'组员{index}学号', '点击填写学号')
        cells[3].text = '1/3（约 33.33%）'
    document.add_paragraph('合计：3 × 1/3 = 100%。', 'Caption')

    document.add_paragraph('均分任务安排', 'Heading 2')
    labels = ['成员 1 · 图像实验与特征分析', '成员 2 · 时序、表格实验与指标核验', '成员 3 · 财务 Agent 与工程交付']
    for label, member in zip(labels, config['members']):
        document.add_paragraph(label, 'Heading 3')
        document.add_paragraph(member['work'])
    document.add_paragraph('共同工作：交叉检查代码和结果，讨论实验结论，核对报告与提交材料。任务可由三人协商调整，最终版本由全体组员确认。')
    document.add_paragraph('组员确认', 'Heading 2')
    paragraph = document.add_paragraph()
    for index in range(1, 4):
        paragraph.add_run(f'成员 {index}：')
        field(paragraph, f'MEMBER_{index}_SIGN', f'组员{index}确认', '________')
        if index < 3:
            paragraph.add_run('    ')
    paragraph = document.add_paragraph()
    paragraph.add_run('确认日期：')
    field(paragraph, 'CONFIRM_DATE', '确认日期', '____年__月__日')
    document.add_paragraph('填写方式：在 Word 中点击姓名、学号等字段输入；如需更新报告封面，同步填写 submission_config.json 后重新生成报告。', 'Caption')
    OUT.mkdir(parents=True, exist_ok=True)
    document.save(destination)
    # Structural checks supplement the subsequent rendering review.
    from zipfile import ZipFile
    from lxml import etree
    with ZipFile(destination) as archive:
        xml = etree.fromstring(archive.read('word/document.xml'))
    namespaces = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    controls = xml.xpath('//w:sdtPr/w:tag/@w:val', namespaces=namespaces)
    assert len(controls) == len(set(controls)) == (11 if url.startswith('https://') else 12)
    assert [int(c) for c in xml.xpath('//w:tblGrid/w:gridCol/@w:w', namespaces=namespaces)] == widths
    assert all(int(v) == usable for v in xml.xpath('//w:tblPr/w:tblW/@w:w', namespaces=namespaces))
    print(f'Built {destination}; fillable fields: {len(controls)}')


if __name__ == '__main__':
    main()
