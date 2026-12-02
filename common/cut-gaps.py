# 声の中の長すぎる間を詰め、前後の無音を落とす（declick.py のあと、書き出しの前に実行）。
#   uv run -q --with numpy python -I cut-gaps.py          … script.json の全場面
#   GAP=0.6 uv run -q --with numpy python -I cut-gaps.py  … 文の中の間の上限（秒。既定 0.4）
# その場で書き換える。詰めたあとの間は上限以下なので、何度実行しても同じ結果になる。
# ffmpeg の silenceremove は息や小さな雑音で間が途切れて詰まらなかったので、10ms ごとの音量で決める。
import json
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GAP = float(os.environ.get('GAP', 0.4))
EDGE = 0.05  # 前後に残す無音（秒）
FLOOR = -45  # これより小さい音は無音とみなす（dB）

for s in json.load(open(os.path.join(HERE, 'script.json')))['scenes']:
    path = os.path.join(HERE, 'audio', f"{s['id']}.wav")
    if not os.path.exists(path):
        continue
    with wave.open(path) as w:
        params, rate = w.getparams(), w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    hop = rate // 100
    frames = x[: len(x) // hop * hop].reshape(-1, hop).astype(float) / 32768
    loud = 20 * np.log10(np.sqrt((frames**2).mean(1)) + 1e-9) > FLOOR
    if not loud.any():
        continue
    first, last = np.argmax(loud), len(loud) - np.argmax(loud[::-1])
    keep = np.zeros(len(loud), bool)
    keep[max(first - int(EDGE * 100), 0) : min(last + int(EDGE * 100), len(loud))] = True
    # 文の中の無音が GAP より長ければ、真ん中を抜いて GAP にする
    i, limit = first, int(GAP * 100)
    while i < last:
        if loud[i]:
            i += 1
            continue
        j = i
        while j < last and not loud[j]:
            j += 1
        if j - i > limit:
            keep[i + limit // 2 : j - (limit - limit // 2)] = False
        i = j
    y = x[: len(loud) * hop].reshape(-1, hop)[keep].ravel()
    with wave.open(path, 'wb') as w:
        w.setparams(params)
        w.writeframes(y.tobytes())
    print(f"{s['id']} {len(x) / rate:.2f} → {len(y) / rate:.2f}")
