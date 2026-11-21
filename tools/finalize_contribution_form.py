"""Preserve the user-filled form and prepare a clean final copy for submission."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree

ROOT=Path(__file__).resolve().parents[1]
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def main():
    config=json.loads((ROOT/'submission_config.json').read_text('utf-8'))
    source=ROOT/'output/report/小组分工明细表_三人均分_可填写.docx'
    target=ROOT/'output/report/小组分工明细表.docx'
    url=config['repository_url']
    if not url.startswith(('https://github.com/','https://gitlab.com/')):
        raise ValueError('A real repository URL is required for the final form')
    with ZipFile(source) as archive:
        parts={name:archive.read(name) for name in archive.namelist()}
    document=etree.fromstring(parts['word/document.xml'])
    for control in document.xpath('//w:sdt',namespaces=NS):
        tag=control.xpath('string(w:sdtPr/w:tag/@w:val)',namespaces=NS)
        if tag=='GROUP_CLASS':
            paragraph=control.getparent()
            while paragraph is not None and paragraph.tag!='{'+NS['w']+'}p':paragraph=paragraph.getparent()
            if paragraph is not None:paragraph.getparent().remove(paragraph)
        elif tag=='REPOSITORY_URL':
            texts=control.xpath('.//w:t',namespaces=NS)
            texts[0].text=url
            for node in texts[1:]:node.text=''
    visible=''.join(document.xpath('//w:t/text()',namespaces=NS))
    for member in config['members']:
        assert member['name'] in visible and member['student_id'] in visible, 'Filled source and config differ'
    assert '点击填写' not in visible and '待填写' not in visible
    parts['word/document.xml']=etree.tostring(document,xml_declaration=True,encoding='UTF-8',standalone=True)
    for name in parts:
        if name.startswith('word/footer') and name.endswith('.xml'):
            footer=etree.fromstring(parts[name]);texts=footer.xpath('//w:t',namespaces=NS)
            if texts:
                texts[0].text='数据挖掘导论 2026 · 小组分工明细表'
                for node in texts[1:]:node.text=''
                parts[name]=etree.tostring(footer,xml_declaration=True,encoding='UTF-8',standalone=True)
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for name,data in parts.items():archive.writestr(name,data)
    print('Prepared final form:',target)


if __name__=='__main__':main()
