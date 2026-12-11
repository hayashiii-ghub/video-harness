# 場面ごとの声を聞き取り（asr.py）、字ごとの時刻を audio/words.json に書く（縦の Shorts の書き出し（common/shorts.py）がテロップの切り替えに使う）。
#   python3 -I words.py   … cut-gaps.py のあと、tools/render.py の前に
# 時刻は等倍の場面の声の上の秒（tools/render.py が速さと場面の位置に直す）。
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr  # noqa: E402

out = {}
for sc in json.load(open('script.json'))['scenes']:
    out[sc['id']] = asr.words(f"audio/{sc['id']}.wav")
    print(sc['id'], ''.join(w['w'] for w in out[sc['id']]))
json.dump(out, open('audio/words.json', 'w'), ensure_ascii=False, indent=1)
