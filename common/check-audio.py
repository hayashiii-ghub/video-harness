# 場面の声（audio/<id>.wav）を機械で下見し、Neon に聞かせるときの手がかりを出す。読めたか・自然かは、Neon が聞いて決める。
#   uv run -q --with numpy --with praat-parselmouth python -I check-audio.py [--take <名前>] [<id> …]   （id なしなら声のある全場面）
#   --take を付けると、audio/<id>.wav ではなく、丸ごとの声を切った audio/takes/<id>-<名前>.wav を見る
# 出す物：
# ・上ずり：200〜350 Hz が 0.2 秒以上続く（ふつうは 105〜130 Hz）。450 Hz を超える短い所は、低い倍音が弱い所を Praat が読み違えた物なので数えない。
# ・声の高さの真ん中（全場面）：110 Hz を下回ると低すぎる。
# ・砂嵐：声が終わって静かになったあとに、平らな雑音が 60ms 以上続く。
# ・終わりの30msが -45 dB より大きい：声のあとの雑音や「プツッ」が最後まで続いている。
#   まとめ読みの終わりの「プツッ」は80msほどあって declick.py では消えず、cut-gaps.py のあとは長さもふつうに見えるので、これでしか分からない。
# ・1字あたりの秒が、声のある全場面のふつう（真ん中の値）の2倍より長い（まとめ読みの最後の場面に、長い雑音が付くことがある）。
import json
import os
import statistics
import sys
import wave

import numpy as np
import parselmouth

ROOT = os.path.dirname(os.path.abspath(__file__))
HIGH_SEC, LOW_HZ = 0.2, 110
args = sys.argv[1:]
take = args[args.index('--take') + 1] if '--take' in args else None
args = [x for x in args if x not in ('--take', take)]
wav = lambda i: os.path.join(ROOT, 'audio', f'takes/{i}-{take}.wav' if take else f'{i}.wav')
db = lambda x: 20 * np.log10(np.sqrt(np.mean(x * x, axis=-1)) + 1e-12)
sc = {x['id']: x for x in json.load(open(os.path.join(ROOT, 'script.json'), encoding='utf-8'))['scenes'] if x['tts'] and os.path.exists(wav(x['id']))}
ids = args or list(sc)
if missing := [i for i in ids if i not in sc]:
    sys.exit(f"声か台本の無い場面：{' '.join(missing)}")


def load(p):
    with wave.open(p) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32768, w.getframerate()


def pitch(p):
    return parselmouth.Sound(p).to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=600).selected_array['frequency']


def high_run(f):
    """200〜350 Hz が続くいちばん長い所（秒）"""
    best, i = 0, 0
    while i < len(f):
        j = i
        while j < len(f) and f[j] > 200:
            j += 1
        if j > i and np.median(f[i:j]) <= 350:
            best = max(best, j - i)
        i = j + 1
    return best / 100


def tail_noise(a, sr):
    """声が終わって静かになったあとに、平らな雑音が 60ms 以上続くか（「砂嵐」に聞こえる）"""
    h = int(0.02 * sr)
    fr = []
    for i in range(0, len(a) - h + 1, h):
        x = a[i:i + h]
        sp = np.abs(np.fft.rfft(x * np.hanning(h))) + 1e-9
        fr.append((db(x), np.exp(np.mean(np.log(sp))) / np.mean(sp)))
    speech = [k for k, (d, fl) in enumerate(fr) if d > -45 and fl < 0.35]
    run = 0
    for k in range((speech[-1] + 1) if speech else 0, len(fr)):
        run = run + 1 if fr[k][0] > -50 and fr[k][1] > 0.6 else 0
        if run >= 3:
            return True
    return False


if __name__ == '__main__':
    a, sr = {}, {}
    for i in sc:
        a[i], sr[i] = load(wav(i))
    per = {i: len(a[i]) / sr[i] / max(len(sc[i]['tts']), 1) for i in sc}
    usual = statistics.median(per.values())
    hz, bad = [], 0
    for i in ids:
        f = pitch(wav(i))
        hz += list(f[f > 0])
        why = []
        if (hi := high_run(f)) >= HIGH_SEC:
            why.append(f'上ずり {hi:.2f}秒')
        if tail_noise(a[i], sr[i]):
            why.append('声のあとの砂嵐')
        if (end := db(a[i][-int(0.03 * sr[i]):])) > -45:
            why.append(f'終わりの30ms {end:.0f} dB')
        if per[i] > 2 * usual:
            why.append(f'1字 {per[i]:.2f}秒（ふつう {usual:.2f}秒）')
        if why:
            bad += 1
            print(f"{i} {'、'.join(why)}")
    mid = np.median(hz) if hz else 0
    print(f'見た {len(ids)} 場面、手がかりのある場面 {bad}。声の高さの真ん中 {mid:.0f} Hz' + (f'（{LOW_HZ} Hz より低い）' if mid < LOW_HZ else ''))
