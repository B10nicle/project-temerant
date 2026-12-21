#!/usr/bin/env python3
"""Independent content and navigation audit for the preview edition."""
import argparse, base64, hashlib, json, posixpath, re, subprocess, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit, unquote
from build import load, group, TITLE, NOTICE

def h(s): return hashlib.sha256(s).hexdigest()

def audit_epub(path, chapters, cover):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        assert len(names)==len(set(names)) and z.testzip() is None
        first=z.infolist()[0]
        assert first.filename=='mimetype' and first.compress_type==zipfile.ZIP_STORED
        assert z.read('mimetype')==b'application/epub+zip'
        container=ET.fromstring(z.read('META-INF/container.xml'))
        opf=container.find('.//{*}rootfile').get('full-path')
        root=ET.fromstring(z.read(opf)); base=posixpath.dirname(opf)
        assert root.get('version')=='3.0' and root.find('.//{*}title').text==TITLE
        assert root.find('.//{*}language').text=='ru' and root.find('.//{*}creator') is None
        manifest=root.findall('.//{*}manifest/{*}item')
        items={i.get('id'):i for i in manifest}
        assert len(items)==len(manifest)
        assert len({i.get('href') for i in manifest})==len(manifest)
        def resolve(href, base=base):
            u=urlsplit(href); assert not u.scheme and not u.netloc and not u.query
            p=posixpath.normpath(posixpath.join(base,unquote(u.path)))
            assert p in names, p
            if u.fragment:
                assert ET.fromstring(z.read(p)).find(f".//*[@id='{u.fragment}']") is not None
            return p
        for item in manifest: resolve(item.get('href'))
        expected=['cover','title','nav']; toc=[]
        for idx,(part, cs) in enumerate(group(chapters)):
            if part:
                expected.append(f'part{idx}');toc.append((f'part{idx}.xhtml',part,1))
            for c in cs:
                expected.append('ch'+c['id']);toc.append(('ch'+c['id']+'.xhtml',c['title'],2 if part else 1))
        assert [x.get('idref') for x in root.findall('.//{*}spine/{*}itemref')]==expected
        navs=[i for i in manifest if 'nav' in i.get('properties','').split()]
        assert len(navs)==1
        nav=ET.fromstring(z.read(resolve(navs[0].get('href'))))
        ol=nav.find('.//{*}nav/{*}ol')
        found=[]
        def walk(ol,depth):
            for li in ol.findall('{*}li'):
                a=li.find('{*}a');resolve(a.get('href'))
                found.append((a.get('href'),''.join(a.itertext()),depth))
                child=li.find('{*}ol')
                if child is not None: walk(child,depth+1)
        walk(ol,1);assert found==toc
        ncx=ET.fromstring(z.read(resolve(items['ncx'].get('href')))); found=[]
        def walk_ncx(el,depth):
            for pt in el.findall('{*}navPoint'):
                href=pt.find('{*}content').get('src');resolve(href)
                found.append((href,pt.find('{*}navLabel/{*}text').text,depth,int(pt.get('playOrder'))))
                walk_ncx(pt,depth+1)
        walk_ncx(ncx.find('{*}navMap'),1)
        assert [x[:3] for x in found]==toc
        assert [x[3] for x in found]==list(range(1,141))
        for c in chapters:
            doc=ET.fromstring(z.read(resolve('ch'+c['id']+'.xhtml')))
            assert doc.find('.//{*}h1').text==c['title']
            assert [''.join(p.itertext()) for p in doc.findall('.//{*}p')]==[b['text'] for b in c['blocks']]
        assert z.read(resolve(items['cover-image'].get('href')))==cover
        assert items['cover-image'].get('properties')=='cover-image'
        for i in manifest:
            if i.get('media-type')!='application/xhtml+xml':continue
            p=resolve(i.get('href'));d=ET.fromstring(z.read(p))
            for el in d.iter():
                for attr in ('src','href'):
                    if attr in el.attrib: resolve(el.get(attr),posixpath.dirname(p))
        return {'entries':len(names),'manifest_items':len(items),'spine_items':len(expected),'nav_links':len(toc),'ncx_links':len(found),'text_sections':len(chapters),'sha256':h(path.read_bytes())}

def audit_fb2(path, chapters, cover):
    root=ET.parse(path).getroot()
    assert root.find('.//{*}title-info/{*}book-title').text==TITLE
    assert root.find('.//{*}title-info/{*}lang').text=='ru'
    assert not ''.join(root.find('.//{*}title-info/{*}author').itertext()).strip()
    href=root.find('.//{*}coverpage/{*}image').get('{http://www.w3.org/1999/xlink}href')
    assert base64.b64decode(root.find(f"{{*}}binary[@id='{href[1:]}']").text)==cover
    body=root.find('{*}body'); found=[]
    sections=body.findall('{*}section')
    assert len(sections)==8
    for (part,cs),sec in zip(group(chapters),sections):
        if part:
            assert sec.find('{*}title/{*}p').text==part
            sub=sec.findall('{*}section')
        else: sub=[sec]
        assert len(sub)==len(cs)
        for ch,s in zip(cs,sub):
            assert s.get('id')=='ch'+ch['id'] and s.find('{*}title/{*}p').text==ch['title']
            got=[]
            for e in s:
                k=e.tag.split('}')[-1]
                if k=='p':got.append(''.join(e.itertext()))
                elif k=='poem':got.extend(''.join(v.itertext()) for v in e.findall('.//{*}v'))
            assert got==[b['text'] for b in ch['blocks']]
            found.append(ch['id'])
    assert len(found)==len(set(found))==134
    return {'parts':6,'text_sections':len(found),'sha256':h(path.read_bytes())}

def main():
    p=argparse.ArgumentParser();p.add_argument('--manuscript',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--fb2-schema',type=Path);args=p.parse_args()
    chapters=load(args.manuscript);out=args.output;cover=(out/'cover.jpg').read_bytes()
    report={'source_sections':len(chapters),'source_words':sum(c['words'] for c in chapters),'cover_sha256':h(cover)}
    report['epub']=audit_epub(out/(TITLE+'.epub'),chapters,cover)
    report['fb2']=audit_fb2(out/(TITLE+'.fb2'),chapters,cover)
    if args.fb2_schema:
        subprocess.run(['xmllint','--noout','--nonet','--schema',str(args.fb2_schema),str(out/(TITLE+'.fb2'))],check=True)
        report['fb2']['xsd']='passed'
    else:report['fb2']['xsd']='not run'
    (out/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
