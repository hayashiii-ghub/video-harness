# まとめて読ませた声（audio/batch/<最初>__<最後>.wav、gen-batch.mjs が作る）を場面ごとに切り分けて audio/<id>.wav にする。
#   uv run -q --with numpy --with mlx-whisper --with pykakasi python -I split-batch.py audio/batch/c07-02__c07-09.wav
# 段落の間だけでは文の中の間と長さが変わらず切り違えるので、文字起こしと台本の tts を「かな」にそろえて並べ、
# 前の場面の最後に合った文字の時刻と、次の場面の最初に合った文字の時刻のあいだで、いちばん長い無音の真ん中で切る。
# 最後の場面には、まとめ読みの終わりに付いた物（約50秒の雑音と「プツッ」、2回目の読み）もそのまま入る。check-audio.py で探す。
# batch の範囲にある全場面の audio/<id>.wav を上書きする。1場面だけ読ませ直したあとに古い batch を切り直すと、直した声が元に戻る。
# mlx-whisper を使うので、Apple Silicon でだけ動く。
import difflib
import json
import os
import re
import sys
import wave

import mlx_whisper
import numpy as np
import pykakasi

ROOT = os.path.dirname(os.path.abspath(__file__))
path = sys.argv[1]
first, last = os.path.basename(path)[:-4].split('__')
scenes = json.load(open(os.path.join(ROOT, 'script.json')))['scenes']
ids = [x['id'] for x in scenes]
run = [scenes[i] for i in range(ids.index(first), ids.index(last) + 1)]
kks = pykakasi.kakasi()
hira = lambda t: ''.join(r['hira'] for r in kks.convert(t))
norm = lambda t: re.sub(r'[\s、。？！?!「」『』…・,.　ー]', '', hira(t))

with wave.open(path) as w:
    params, rate = w.getparams(), w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
hop = rate // 100
fr = x[: len(x) // hop * hop].reshape(-1, hop).astype(float) / 32768
loud = 20 * np.log10(np.sqrt((fr**2).mean(1)) + 1e-9) > -45

res = mlx_whisper.transcribe(path, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language='ja', word_timestamps=True)
chars, times = [], []
for seg in res['segments']:
    for wd in seg.get('words', []):
        t = norm(wd['word'])
        for k, ch in enumerate(t):
            chars.append(ch)
            times.append(wd['start'] + (wd['end'] - wd['start']) * (k + 0.5) / max(len(t), 1))
heard = ''.join(chars)
script = ''
starts = []
for s in run:
    starts.append(len(script))
    script += norm(s['tts'])
blocks = difflib.SequenceMatcher(None, script, heard, autojunk=False).get_matching_blocks()


matched = {}
for a_, b_, n in blocks:
    for k in range(n):
        matched[a_ + k] = times[b_ + k]
bounds = [0]
for k in range(1, len(run)):
    before = [matched[p] for p in range(starts[k - 1], starts[k]) if p in matched]
    after = [matched[p] for p in range(starts[k], starts[k + 1] if k + 1 < len(run) else len(script)) if p in matched]
    t0 = (before[-1] if before else 0) - 0.2
    t1 = (after[0] if after else len(loud) / 100) + 0.2
    lo, hi = max(int(t0 * 100), 1), min(int(t1 * 100), len(loud) - 1)
    best, i = None, lo
    while i < hi:
        if loud[i]:
            i += 1
            continue
        j = i
        while j < hi and not loud[j]:
            j += 1
        if best is None or j - i > best[1] - best[0]:
            best = (i, j)
        i = j
    cut = (best[0] + best[1]) // 2 if best else int((t0 + t1) * 50)
    bounds.append(cut * hop)
    print(f"{run[k]['id']} の頭：前の終わり {t0 + 0.2:.2f}s／次の始まり {t1 - 0.2:.2f}s → 切れ目 {cut / 100:.2f}s（無音 {(best[1] - best[0]) / 100 if best else 0:.2f}s）")
bounds.append(len(x))
for k, s in enumerate(run):
    with wave.open(os.path.join(ROOT, 'audio', f"{s['id']}.wav"), 'wb') as w:
        w.setparams(params)
        w.writeframes(x[bounds[k] : bounds[k + 1]].tobytes())
