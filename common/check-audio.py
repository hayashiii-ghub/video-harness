# 場面の声を確かめ、外れた場面だけ出す（split-batch.py のあとに。declick.py・cut-gaps.py のあとでもよい）。
#   uv run -q --with numpy --with mlx-whisper --with pykakasi python -I check-audio.py c07-02 c07-03 …   （引数なしなら声のある全場面）
# 外れとみなすもの：
# ・聞き取り（mlx-whisper）と台本の近さが0.8より低い（読み飛ばし・言い違い・最後の場面を2回読む）。
#   英語名や数字の書き方の違いで低く出ないよう、読み（かな）にそろえ、tts と text の近いほうを取る。文の頭の「……」は「ええ」と読まれたことがある。
# ・1字あたりの秒が、声のある全場面のふつう（真ん中の値）の2倍より長い（まとめ読みの最後の場面に約50秒の雑音が付いた）。
# ・終わりの30msが -45 dB より大きい（声のあとの雑音や「プツッ」が最後まで続いている）。
#   最後の0.3秒の雑音が「砂嵐」に聞こえたことがある。cut-gaps.py のあとは最後の0.3秒に声の終わりが入るので、終わりの30msで見る。
#   まとめ読みの終わりの「プツッ」は80msほどあって declick.py では消えず、cut-gaps.py のあとは長さもふつうに見えるので、これでしか分からない。
# 外れた場面は audio/<id>.wav を消して、gen-batch.mjs でその場面だけ読ませ直す。
import difflib
import json
import os
import re
import statistics
import sys
import wave

import mlx_whisper
import numpy as np
import pykakasi

ROOT = os.path.dirname(os.path.abspath(__file__))
wav = lambda i: os.path.join(ROOT, 'audio', f'{i}.wav')
sc = {x['id']: x for x in json.load(open(os.path.join(ROOT, 'script.json')))['scenes'] if x['tts'] and os.path.exists(wav(x['id']))}
ids = sys.argv[1:] or list(sc)
if missing := [i for i in ids if i not in sc]:
    sys.exit(f"声か台本の無い場面：{' '.join(missing)}")
kks = pykakasi.kakasi()
norm = lambda t: re.sub(r'[\s、。？！?!「」『』…・,.　ー]', '', ''.join(r['hira'] for r in kks.convert(t)))


def measure(i):
    # 長さ（秒）と、終わりの30msの大きさ（dB）
    with wave.open(wav(i)) as w:
        n, sr = w.getnframes(), w.getframerate()
        w.setpos(max(n - int(0.03 * sr), 0))
        end = np.frombuffer(w.readframes(n), np.int16).astype(float) / 32768
    return n / sr, 20 * np.log10(np.sqrt((end**2).mean()) + 1e-9)


m = {i: measure(i) for i in sc}
per = {i: m[i][0] / max(len(norm(sc[i]['tts'])), 1) for i in sc}
usual = statistics.median(per.values())
bad = 0
for i in ids:
    h = mlx_whisper.transcribe(wav(i), path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language='ja')['text']
    r = max(difflib.SequenceMatcher(None, norm(t), norm(h)).ratio() for t in (sc[i]['tts'], sc[i].get('text', '')))
    why = []
    if r < 0.8:
        why.append(f'聞き取りの近さ {r:.2f}')
    if per[i] > 2 * usual:
        why.append(f'1字 {per[i]:.2f}秒（ふつう {usual:.2f}秒）')
    if m[i][1] > -45:
        why.append(f'終わりの30ms {m[i][1]:.0f} dB')
    if why:
        bad += 1
        print(f"{i} {'、'.join(why)}\n  台本:{sc[i].get('text') or sc[i]['tts']}\n  聞取:{h}")
print(f'確かめた {len(ids)}、外れ {bad}')
