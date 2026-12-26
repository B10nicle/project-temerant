#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ -d ../manuscript ]]; then
  manuscript=../manuscript
else
  manuscript=source/manuscript
fi
cover="${1:-}"
if [[ -z "$cover" && -f source/cover-original.png ]]; then cover=source/cover-original.png; fi
if [[ -z "$cover" && -f source/image.png ]]; then cover=source/image.png; fi
if [[ -z "$cover" && -f source/image.webp ]]; then cover=source/image.webp; fi
args=(--manuscript "$manuscript" --output output)
if [[ -n "$cover" ]]; then args+=(--cover "$cover"); fi
python3 tools/build.py "${args[@]}"
swiftc -module-cache-path output/swift-cache -O tools/build_pdf.swift -o output/build_pdf
title="$(python3 -c 'import json; print(json.load(open("output/book.json"))["title"])')"
pdf_args=(output/book.json "output/${title}.pdf")
if [[ -n "$cover" ]]; then pdf_args+=(output/cover.jpg); fi
output/build_pdf "${pdf_args[@]}"
