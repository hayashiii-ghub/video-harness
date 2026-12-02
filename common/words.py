# 場面ごとの声を文字起こしし、言葉ごとの時刻を audio/words.json に書く（型の tools/render.py が、テロップや帯の切り替えの時刻に使う）。
#   uv run -q --with mlx-whisper python -I words.py   … cut-gaps.py のあと、tools/render.py の前に
# 時刻は等倍の場面の声の上の秒（tools/render.py が速さと場面の位置に直す）。
import json

import mlx_whisper

out = {}
for sc in json.load(open('script.json'))['scenes']:
    r = mlx_whisper.transcribe(f"audio/{sc['id']}.wav", path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language='ja', word_timestamps=True)
    out[sc['id']] = [{'w': w['word'], 's': w['start'], 'e': w['end']} for seg in r['segments'] for w in seg['words']]
    print(sc['id'], ''.join(w['w'] for w in out[sc['id']]))
json.dump(out, open('audio/words.json', 'w'), ensure_ascii=False, indent=1)
