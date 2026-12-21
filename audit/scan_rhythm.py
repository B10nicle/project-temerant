#!/usr/bin/env python3
"""Reproduce the chapter and separator-fragment flags (not a literary classifier)."""
import argparse,json,re,statistics,hashlib
from pathlib import Path
WORD=re.compile(r'[А-Яа-яЁё]+(?:[-‑][А-Яа-яЁё]+)*')
def scan(book):
    rows=[]
    for c in book['chapters']:
        fragments=[0];dialogs=0
        for b in c['blocks']:
            if b['kind']=='break':fragments.append(0)
            else:fragments[-1]+=len(WORD.findall(b['text']))
            dialogs+=b['text'].startswith('—')
        rows.append(dict(id=c['id'],title=c['title'],source_sha256=c['sha256'],words=c['words'],fragment_words=fragments,dialogue_start_percent=round(100*dialogs/len(c['blocks']),2)))
    main=rows[1:-1]
    windows=[dict(first=main[i]['id'],last=main[i+4]['id'],words=sum(r['words'] for r in main[i:i+5])) for i in range(len(main)-4)]
    return dict(total_sections=len(rows),total_words=sum(r['words'] for r in rows),chapters=rows,main_chapter_mean=round(statistics.mean(r['words'] for r in main),2),main_chapter_median=statistics.median(r['words'] for r in main),long_chapters=[r['id'] for r in main if r['words']>=3500],fragments_over_900=[r['id'] for r in main if max(r['fragment_words'])>900],five_chapter_windows=sorted(windows,key=lambda r:-r['words']),method='Words include headings in totals; fragment words exclude headers and scene-break markers. Dialogue start is only a proxy. Thresholds are triage markers, not defects.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('book',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.write_text(json.dumps(scan(json.loads(a.book.read_text())),ensure_ascii=False,indent=2)+'\n')
