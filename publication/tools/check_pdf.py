#!/usr/bin/env python3
"""Check every PDF chapter, TOC row, footer and paragraph split using PDFKit extraction."""
import argparse, bisect, json, re, unicodedata, hashlib
from pathlib import Path
from build import group, PARTS, TITLE

def norm(s): return re.sub(r'\s+','',unicodedata.normalize('NFKC', s))

def check(src, out):
    pages=json.loads((out/'pdf-pages.json').read_text())
    rows=json.loads((out/'pdf-toc.json').read_text())
    chapters=json.loads(src.read_text())['chapters']
    assert len(pages)>1000 and all(abs(x['width']-419.53)<.1 and abs(x['height']-595.28)<.1 for x in pages)
    titles={norm(c['title']):c['id'] for c in chapters}
    starts=[(titles[norm(x['text'].strip().splitlines()[0])],i+1) for i,x in enumerate(pages) if x['text'].strip() and norm(x['text'].strip().splitlines()[0]) in titles]
    assert [x[0] for x in starts]==[c['id'] for c in chapters]
    targets=dict(starts)
    parts={f'{i:03}':title for i,title in PARTS}
    expected=[]
    for c in chapters:
        cid=c['id']
        if cid in parts:
            t=parts[cid]
            actual=pages[targets[cid]-2]['text']
            assert norm(actual).casefold()==norm(t.replace('.','',1)).casefold(), (cid,actual)
            expected.append((norm(t),targets[cid]-1))
        expected.append((norm(c['title']),targets[cid]))
    assert len(rows)==len(expected)==140
    assert [(norm(x['title']),int(x['target'].strip())) for x in rows]==expected
    parsed_paragraphs=0; splits=0; orphans=[]; widows=[]; extracted_chars=0; footer_count=0
    for j,(cid,start) in enumerate(starts):
        c=chapters[j];end=(starts[j+1][1]-1 if j+1<len(starts) else len(pages))-(j+1<len(starts) and starts[j+1][0] in parts)
        pos=0; line_ranges=[]; boundaries=[]; texts=[]
        for ix in range(start-1,end):
            lines=pages[ix]['text'].strip().splitlines()
            assert lines[-1].strip()==str(ix+1),(cid,ix+1)
            footer_count+=1
            lines=lines[1:-1] if ix==start-1 else lines[:-1]
            for l in lines:
                prev=pos;pos+=len(norm(l));line_ranges.append((prev,pos))
            if ix+1<end:boundaries.append((ix+1,len(line_ranges)))
            texts.extend(lines)
        actual=norm(''.join(texts)); source=norm(''.join(b['text'] for b in c['blocks']))
        assert actual==source, f'Text mismatch: {cid}'
        extracted_chars+=len(actual)
        paragraphs=[];pos=0
        for b in c['blocks']:
            le=len(norm(b['text']));paragraphs.append((pos,pos+le));pos+=le
        parsed_paragraphs+=len(paragraphs)
        ends=[v[1] for v in paragraphs]
        for page,k in boundaries:
            if k<=0 or k>=len(line_ranges):continue
            cut=line_ranges[k][0];idx=bisect.bisect_right(ends,cut)
            if idx>=len(paragraphs):continue
            a,b=paragraphs[idx]
            if a<cut<b:
                splits+=1
                if line_ranges[k-1][0]<=a:orphans.append((cid,page))
                if line_ranges[k][1]>=b:widows.append((cid,page+1))
    report={'pages':len(pages),'toc_links_verified':len(rows),'text_sections':len(starts),'body_blocks':parsed_paragraphs,'normalized_text_characters':extracted_chars,'body_footers_verified':footer_count,'paragraph_splits':splits,'possible_orphans':len(orphans),'possible_widows':len(widows),'orphan_examples':orphans[:10],'widow_examples':widows[:10],'sha256':hashlib.sha256((out/(TITLE+'.pdf')).read_bytes()).hexdigest()}
    (out/'pdf-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--book',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();check(a.book,a.output)
