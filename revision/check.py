#!/usr/bin/env python3
"""Stage X mechanical integrity check. Not a literary reading."""
import argparse
import hashlib
import json
import re
from pathlib import Path

WORD = re.compile(r'[А-Яа-яЁё]+(?:[-‑][А-Яа-яЁё]+)*')
ROOT = Path(__file__).resolve().parents[1]
IDS = [f'{n:03}' for n in range(133)] + ['epilogue']


def markers(text):
    return [line for line in text.splitlines()
            if line.startswith('#') or line.strip() == '* * *']


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--working', type=Path, default=ROOT / 'manuscript')
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--overlay', type=Path)
    args = parser.parse_args()
    expected = json.loads((ROOT / 'audit/structure-metrics.json').read_text())
    hashes = expected['source_chapter_sha256']
    assert set(hashes) == set(IDS), 'Unexpected baseline chapter identifiers'
    manifest = json.loads((ROOT / 'revision/manifest.json').read_text())
    changed = {}
    issues = []
    total = 0
    repeats = []
    for chapter in IDS:
        name = chapter + '.md'
        path = args.working / name
        if args.overlay and (args.overlay / name).is_file():
            path = args.overlay / name
        text = path.read_text()
        digest = sha(text)
        total += len(WORD.findall(text))
        if digest != hashes[chapter]:
            changed[chapter] = digest
        if args.baseline:
            original = (args.baseline / name).read_text()
            assert sha(original) == hashes[chapter], f'Baseline changed: {chapter}'
            assert markers(original) == markers(text), f'Heading or scene break changed: {chapter}'
        for a,b in [('«','»'),('(',')'),('„','“')]:
            if text.count(a) != text.count(b):
                issues.append({'chapter':chapter,'delimiter':a+b})
        seen = {}
        for i,line in enumerate(text.splitlines(),1):
            if len(line.split()) >= 12:
                if line in seen:
                    repeats.append({'chapter':chapter,'lines':[seen[line],i]})
                seen[line] = i
    assert changed == manifest['changed_sha256'], 'Unexpected changed or missing chapter'
    assert total == manifest['working_words'], 'Word count differs from manifest'
    assert not issues, issues
    print(json.dumps({'sections':len(IDS),'words':total,'changed_chapters':sorted(changed),
                      'baseline_checked':bool(args.baseline),
                      'unbalanced_delimiters':issues,
                      'long_exact_repeated_lines_for_review':repeats},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
