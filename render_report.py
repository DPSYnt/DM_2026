"""Render every final PDF page and check for text outside the page / missing glyphs."""
from pathlib import Path
import json
import pymupdf
from PIL import Image,ImageOps,ImageDraw

ROOT=Path(__file__).resolve().parent


def main():
    output=ROOT/'tmp/pdfs/report';output.mkdir(parents=True,exist_ok=True)
    summaries=[]
    for source in sorted((ROOT/'output/report').glob('*.pdf')):
        pages=[];pdf=pymupdf.open(source)
        for i,page in enumerate(pdf):
            text=page.get_text()
            assert '\x00' not in text,f'Missing glyph on {source.name}, page {i+1}'
            assert len(text.strip())>40,f'Empty page {i+1}'
            for block in page.get_text('dict')['blocks']:
                if block['type']!=0:continue
                x0,y0,x1,y1=block['bbox']
                assert x0>=0 and y0>=0 and x1<=page.rect.width+1 and y1<=page.rect.height+1
            path=output/f'{source.stem}-page-{i+1:02d}.png'
            page.get_pixmap(matrix=pymupdf.Matrix(1.5,1.5),alpha=False).save(path)
            pages.append(path)
        for group in range(0,len(pages),4):
            sheet=Image.new('RGB',(840,1220),'#d7d7d7');draw=ImageDraw.Draw(sheet)
            for j,path in enumerate(pages[group:group+4]):
                with Image.open(path) as im:
                    im.thumbnail((410,580))
                    x=(j%2)*420+(420-im.width)//2;y=(j//2)*610+22
                    sheet.paste(im,(x,y))
                    draw.text(((j%2)*420+12,(j//2)*610+5),f'Page {group+j+1}',fill='black')
            sheet.save(output/f'{source.stem}-contact-{group//4+1}.png')
        summaries.append(dict(file=source.name,pages=len(pdf),missing_glyphs=False,bounds='passed'))
    (output/'render_checks.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summaries,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
