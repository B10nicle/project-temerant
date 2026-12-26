#!/usr/bin/env python3
"""Build a reading edition from the approved Markdown manuscript."""
import argparse, base64, hashlib, html, json, re, uuid, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TITLE = 'Двери из камня'
NOTICE = 'Неофициальная версия третьего дня. Не является произведением Патрика Ротфусса или официальным продолжением цикла.'
ID = 'urn:uuid:' + str(uuid.uuid5(uuid.NAMESPACE_URL, 'https://github.com/B10nicle/project-temerant/reading-edition'))
PARTS = [(1,'Часть первая. Второй голос'),(21,'Часть вторая. Право прохода'),(43,'Часть третья. Дом на два берега'),(67,'Часть четвёртая. За час до колокола'),(91,'Часть пятая. Человек, которого не было'),(113,'Часть шестая. Собственной рукой')]
WORD = re.compile(r'[А-Яа-яЁё]+(?:[-‑][А-Яа-яЁё]+)*')
def esc(s): return html.escape(s, quote=True)
def load(src):
    names = [f'{i:03}.md' for i in range(133)]+['epilogue.md']
    chapters = []
    for name in names:
        text=(src/name).read_text(encoding='utf-8')
        title = next(x.lstrip('# ') for x in text.splitlines() if re.match(r'^#{1,2} (Глава |Пролог\.|Эпилог\.)', x))
        blocks=[]
        for line in text.splitlines():
            if line.startswith('#') or not line.strip(): continue
            if line=='* * *': kind, value='break', '* * *'
            elif line.startswith('> '): kind, value='verse',line[2:].rstrip()
            elif line.startswith('*') and line.endswith('*'): kind, value='italic',line[1:-1]
            else: kind, value='p',line
            blocks.append({'kind':kind,'text':value})
        chapters.append({'id':name[:-3], 'title':title, 'blocks':blocks, 'sha256':hashlib.sha256(text.encode()).hexdigest(), 'words':len(WORD.findall(text))})
    assert len(chapters)==134 and sum(c['words'] for c in chapters)==317712
    return chapters

def group(chapters):
    return [(None,chapters[:1])]+[(title,chapters[start:(PARTS[i+1][0] if i+1<len(PARTS) else 133)]) for i,(start,title) in enumerate(PARTS)]+[(None,chapters[-1:])]

def xhtml(title, body):
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
      '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ru" lang="ru"><head>'
      f'<title>{esc(title)}</title><link rel="stylesheet" type="text/css" href="book.css"/></head><body>{body}</body></html>')

CSS = """body { font-family: serif; margin: 0 5%; line-height: 1.45; color: inherit; }
h1 { font-size: 1.35em; line-height: 1.25; text-align:center; font-weight:normal; margin:2em 0 2em; }
p { margin: 0; text-align: justify; text-indent: 1.2em; orphans:2; widows:2; }
p.first, p.break, p.verse, p.notice { text-indent:0; }
p.break { text-align:center; margin:1em 0; }
p.verse { text-align:left; margin-left:12%; font-style:italic; }
.title { text-align:center; margin: 22% 0 0; } .title p {text-align:center; text-indent:0; margin:1em 0;}
.part { text-align:center; margin-top:28%; } .cover {margin:0; text-align:center;} .cover img {max-width:100%;max-height:100vh;}
nav ol { list-style:none; padding-left:1em; } nav li {margin:.3em 0;} nav a {color:inherit;}
"""
def body_html(ch):
    out=[f'<h1>{esc(ch["title"])}</h1>']; previous='break'
    for b in ch['blocks']:
        k,t=b['kind'],esc(b['text'])
        if k=='break': out.append('<p class="break">* * *</p>')
        elif k=='verse': out.append(f'<p class="verse">{t}</p>')
        elif k=='italic': out.append(f'<p class="first"><em>{t}</em></p>')
        else: out.append(f'<p class="{"first" if previous=="break" else "body"}">{t}</p>')
        previous=k
    return ''.join(out)

def build_epub(chapters,cover,out):
    docs={}; spine=[]; manifest=[]; nav=[]; ncx=[]; order=0
    def add(id,title,body):
        docs[id+'.xhtml']=xhtml(title,body)
        manifest.append(f'<item id="{id}" href="{id}.xhtml" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="{id}"/>')
    def point(id,title,children=''):
        nonlocal order
        order+=1
        return f'<navPoint id="n-{id}" playOrder="{order}"><navLabel><text>{esc(title)}</text></navLabel><content src="{id}.xhtml"/>{children}</navPoint>'
    if cover:
        add('cover',TITLE,'<div class="cover"><img src="cover.jpg" alt="Обложка"/></div>')
        manifest.append('<item id="cover-image" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>')
    add('title',TITLE,f'<div class="title"><h1>{TITLE}</h1><p>Хроника убийцы короля:</p><p>День третий</p><p class="notice">{esc(NOTICE)}</p></div>')
    for idx,(part,items) in enumerate(group(chapters)):
        sub=[]
        if part:
            pid=f'part{idx}';add(pid,part,f'<div class="part"><h1>{esc(part)}</h1></div>')
            order+=1; parentorder=order
        for ch in items:
            cid='ch'+ch['id'];add(cid,ch['title'],body_html(ch));sub.append(f'<li><a href="{cid}.xhtml">{esc(ch["title"])}</a></li>')
        if part:
            nav.append(f'<li><a href="{pid}.xhtml">{esc(part)}</a><ol>{"".join(sub)}</ol></li>')
            children=''.join(point('ch'+ch['id'],ch['title']) for ch in items)
            ncx.append(f'<navPoint id="n-{pid}" playOrder="{parentorder}"><navLabel><text>{esc(part)}</text></navLabel><content src="{pid}.xhtml"/>{children}</navPoint>')
        else:
            nav+=sub; ncx.extend(point('ch'+ch['id'],ch['title']) for ch in items)
    docs['nav.xhtml']=xhtml('Оглавление',f'<nav epub:type="toc" id="toc"><h1>Оглавление</h1><ol>{"".join(nav)}</ol></nav>')
    manifest+=['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>','<item id="css" href="book.css" media-type="text/css"/>','<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>']
    # Display the clickable contents immediately after title.
    i=spine.index('<itemref idref="title"/>');spine.insert(i+1,'<itemref idref="nav"/>')
    opf=f'''<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="ru"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="bookid">{ID}</dc:identifier><dc:title>{TITLE}</dc:title><dc:language>ru</dc:language><dc:description>{esc(NOTICE)}</dc:description><meta property="dcterms:modified">2026-12-26T00:00:00Z</meta>{'<meta name="cover" content="cover-image"/>' if cover else ''}</metadata><manifest>{''.join(manifest)}</manifest><spine toc="ncx">{''.join(spine)}</spine></package>'''
    toc=f'''<?xml version="1.0" encoding="utf-8"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="ru"><head><meta name="dtb:uid" content="{ID}"/><meta name="dtb:depth" content="2"/><meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head><docTitle><text>{TITLE}</text></docTitle><navMap>{''.join(ncx)}</navMap></ncx>'''
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=zipfile.ZIP_STORED)
        z.writestr('META-INF/container.xml','<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="EPUB/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr('EPUB/book.opf',opf); z.writestr('EPUB/book.css',CSS);z.writestr('EPUB/toc.ncx',toc)
        for k,v in docs.items(): z.writestr('EPUB/'+k,v)
        if cover: z.write(cover,'EPUB/cover.jpg')
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        for n in z.namelist():
            if n.endswith(('.xml','.opf','.ncx','.xhtml')): ET.fromstring(z.read(n))
        ns={'h':'http://www.w3.org/1999/xhtml'}
        for ch in chapters:
            root=ET.fromstring(z.read('EPUB/ch'+ch['id']+'.xhtml'))
            got=[''.join(p.itertext()) for p in root.findall('.//h:p',ns)]
            assert got==[x['text'] for x in ch['blocks']], ch['id']

def build_fb2(chapters,cover,out):
    ns='http://www.gribuser.ru/xml/fictionbook/2.0'; xl='http://www.w3.org/1999/xlink'
    ET.register_namespace('',ns);ET.register_namespace('l',xl)
    def elem(parent,k,text=None,**attrs):
        x=ET.SubElement(parent,'{'+ns+'}'+k,attrs);x.text=text;return x
    root=ET.Element('{'+ns+'}FictionBook'); desc=elem(root,'description'); ti=elem(desc,'title-info');elem(ti,'genre','sf_fantasy')
    # FB2 requires an author element; preserve it structurally without naming anyone.
    a=elem(ti,'author');elem(a,'first-name','');elem(a,'last-name','');elem(ti,'book-title',TITLE);annot=elem(ti,'annotation');elem(annot,'p',NOTICE)
    if cover:
        cp=elem(ti,'coverpage');elem(cp,'image',**{'{'+xl+'}href':'#cover.jpg'})
    elem(ti,'lang','ru');di=elem(desc,'document-info');a=elem(di,'author');elem(a,'first-name','');elem(a,'last-name','');elem(di,'date','26 декабря 2026 года',value='2026-12-26');elem(di,'id',ID);elem(di,'version','1.0')
    body=elem(root,'body')
    for part,items in group(chapters):
        parent=body
        if part:
            parent=elem(body,'section');et=elem(parent,'title');elem(et,'p',part)
        for ch in items:
            sec=elem(parent,'section',id='ch'+ch['id']);et=elem(sec,'title');elem(et,'p',ch['title'])
            poem=None;stanza=None
            for b in ch['blocks']:
                k,t=b['kind'],b['text']
                if k=='verse':
                    if poem is None: poem=elem(sec,'poem');stanza=elem(poem,'stanza')
                    elem(stanza,'v',t);continue
                poem=stanza=None
                if k=='italic': p=elem(sec,'p');elem(p,'emphasis',t)
                else: elem(sec,'p',t)
    if cover: elem(root,'binary',base64.b64encode(cover.read_bytes()).decode(),id='cover.jpg',**{'content-type':'image/jpeg'})
    ET.ElementTree(root).write(out,encoding='utf-8',xml_declaration=True)
    parsed=ET.parse(out); assert len(parsed.findall('.//{'+ns+'}section[@id]'))==134
    for ch in chapters:
        sec=parsed.find('.//{'+ns+'}section[@id="ch'+ch['id']+'"]')
        got=[]
        for el in sec:
            k=el.tag.split('}')[-1]
            if k=='p':got.append(''.join(el.itertext()))
            elif k=='poem':got.extend(''.join(v.itertext()) for v in el.findall('.//{'+ns+'}v'))
        assert got==[x['text'] for x in ch['blocks']],ch['id']

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manuscript',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--cover',type=Path);args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    chapters=load(args.manuscript)
    cover=None
    if args.cover:
        from PIL import Image
        im=Image.open(args.cover).convert('RGB');cover=args.output/'cover.jpg';im.save(cover,quality=94,optimize=True)
    build_epub(chapters,cover,args.output/(TITLE+'.epub'))
    build_fb2(chapters,cover,args.output/(TITLE+'.fb2'))
    (args.output/'book.json').write_text(json.dumps({'title':TITLE,'notice':NOTICE,'parts':PARTS,'chapters':chapters},ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'chapters':len(chapters),'words':sum(c['words'] for c in chapters),'cover':str(cover) if cover else None,'text_match_epub_fb2':True},ensure_ascii=False))
if __name__=='__main__':main()
