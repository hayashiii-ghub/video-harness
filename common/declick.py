# 声の間に出る、口を開くときの「っちっ」という短い音（クリック）を消す（声を作ったあと、cut-gaps.py と書き出しの前に実行）。
#   uv run -q --with numpy python -I declick.py             … script.json の全場面（その場で書き換える）
#   uv run -q --with numpy python -I declick.py <場面id> …  … 指定した場面だけ
# 声のかたまり（20ms でならした音量が -50 dB を超えて 40ms 以上続く所）と、その前後 40ms だけを残し、
# それ以外の間にぽつんと出る短い音は 0 にする。長さは変えない。何度実行しても同じ結果になる。
# クリックが間を2つに割っていると cut-gaps.py が間を詰められないので、先に消す。
# 声の複製（Gemini TTS）は、言い出しの前の間に 2〜8ms の高い「ちっ」を入れることが多かった（ある長尺の全178場面で100か所あまり）。
import json
import os
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR = -50  # dB
WIN, HOP = 0.02, 0.005  # ならす幅と刻み（秒）
MINRUN, MARGIN, RAMP = 0.04, 0.04, 0.003  # 声とみなす長さ、前後に残す幅、0 へのつなぎ（秒）


def declick(x, sr):
    hop, win = int(sr * HOP), int(sr * WIN)
    p = np.convolve(x.astype(float) ** 2 / 32768 ** 2, np.ones(win) / win, mode='same')[::hop]
    loud = 10 * np.log10(p + 1e-12) > FLOOR
    keep = np.zeros(len(loud), bool)
    i, removed = 0, 0
    while i < len(loud):
        if not loud[i]:
            i += 1
            continue
        j = i
        while j < len(loud) and loud[j]:
            j += 1
        if (j - i) * HOP >= MINRUN:
            keep[max(i - int(MARGIN / HOP), 0):j + int(MARGIN / HOP)] = True
        else:
            removed += 1
        i = j
    gain = np.repeat(keep.astype(float), hop)[: len(x)]
    gain = np.pad(gain, (0, len(x) - len(gain)), constant_values=gain[-1] if len(gain) else 1.0)
    ramp = int(sr * RAMP)
    gain = np.convolve(gain, np.ones(ramp) / ramp, mode='same')
    return (x * gain).round().astype(np.int16), removed


if __name__ == '__main__':
    ids = sys.argv[1:] or [s['id'] for s in json.load(open(os.path.join(HERE, 'script.json')))['scenes']]
    total = 0
    for i in ids:
        path = os.path.join(HERE, 'audio', f'{i}.wav')
        if not os.path.exists(path):
            continue
        with wave.open(path) as w:
            params, sr = w.getparams(), w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
        y, n = declick(x, sr)
        if n:
            with wave.open(path, 'wb') as w:
                w.setparams(params)
                w.writeframes(y.tobytes())
            lost = 1 - (y.astype(float) ** 2).sum() / max((x.astype(float) ** 2).sum(), 1)
            print(f'{i} 消した短い音 {n}、消えた音のエネルギー {lost * 100:.3f}%')
            total += n
    print('合計', total)
