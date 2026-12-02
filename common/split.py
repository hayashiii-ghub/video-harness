# 丸ごと1回で作った声を、場面ごとの audio/<id>.wav に切り分ける（そのあとは declick.py → cut-gaps.py → words.py → tools/render.py のいつもの手順）。
# whisper の言葉の時刻を、台本の読み上げ文とかなで突き合わせ（yomi.py）、
# 場面の境目では、前の場面の最後の字と次の場面の最初の字のあいだで、いちばん静かな 10ms で切る。
#   uv run -q --with mlx-whisper --with pykakasi --with numpy python -I split.py <作業フォルダ> <丸ごとの wav> [<名前>]
# <名前> を付けると audio/takes/<id>-<名前>.wav に書く（丸ごとの声を何本か作り、場面ごとに選ぶとき）。
import difflib
import json
import os
import sys
import wave

import mlx_whisper
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yomi import heard_kana, kana  # noqa: E402

D, src = sys.argv[1], sys.argv[2]
label = sys.argv[3] if len(sys.argv) > 3 else None
scenes = json.load(open(f'{D}/script.json', encoding='utf-8'))['scenes']
said = [kana(s['tts']) for s in scenes]
ends = np.cumsum([len(x) for x in said])

words = [{'w': w['word'], 's': w['start'], 'e': w['end']} for seg in mlx_whisper.transcribe(
    src, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language='ja', word_timestamps=True)['segments']
    for w in seg['words']]
heard, times = heard_kana(words, 0)
m = difflib.SequenceMatcher(None, ''.join(said), heard, autojunk=False)
pairs = [(b.a + i, b.b + i) for b in m.get_matching_blocks() for i in range(b.size)]
print(f'かなの一致 {m.ratio():.3f}（台本 {len(said and "".join(said))} 字、聞き取り {len(heard)} 字）')

with wave.open(src) as w:
    params, sr = w.getparams(), w.getframerate()
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16)
hop = sr // 100
n = len(a) // hop
lv = 20 * np.log10(np.sqrt(np.mean((a[: n * hop].astype(float) / 32768).reshape(n, hop) ** 2, axis=1)) + 1e-12)
cuts = [0]
for k, e in enumerate(ends[:-1]):
    last = max((hb for ha, hb in pairs if ha < e), default=0)
    first = min((hb for ha, hb in pairs if ha >= e), default=len(heard) - 1)
    t0, t1 = times[last] + 0.08, times[first]  # 最後の字は始まりの時刻なので、少し先から探す
    if t1 <= t0:
        t0, t1 = times[last], times[first] + 0.05
    i0, i1 = int(t0 * 100), max(int(t1 * 100), int(t0 * 100) + 1)
    q = i0 + int(np.argmin(lv[i0:i1]))
    cuts.append(q * hop)
    print(f'  {scenes[k]["id"]}|{scenes[k + 1]["id"]} の境目：{t0:.2f}〜{t1:.2f}秒で探し、{q / 100:.2f}秒（{lv[q]:.0f} dB）で切る')
cuts.append(len(a))
for s, c0, c1 in zip(scenes, cuts, cuts[1:]):
    with wave.open(f'{D}/audio/takes/{s["id"]}-{label}.wav' if label else f'{D}/audio/{s["id"]}.wav', 'wb') as w:
        w.setparams(params)
        w.writeframes(a[c0:c1].tobytes())
    print(f'{s["id"]} {(c1 - c0) / sr:.2f}秒')
