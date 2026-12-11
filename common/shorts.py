# 縦の Shorts の書き出し（型の tools/render.py）で共通の所：
# 画面の組み立て（上から黒・題の帯・映像・下の黒い帯）、声をつなぐ、テロップの時刻、口の開け閉め、書き出し。
# 声は declick.py → cut-gaps.py → words.py のあとの audio/<場面id>.wav と audio/words.json。
import difflib
import json
import math
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yomi import heard_kana, kana  # noqa: E402

W, H, FPS, SR, SPEED = 1080, 1920, 30, 48000, float(os.environ.get('SPEED', 1.1))
# 黒・題の帯・映像・下の黒の境目。帯は 160〜520（題は上下の真ん中）、下の黒は 1610 から
TOP, BAND, FOOT, FOOT_END = 0, 160, 520, 1610
FH = FOOT_END - FOOT
LEAD, GAP, TAIL = 0.1, 0.1, 0.5      # 声の前・場面の間・最後（速さを変えたあとの秒）
TELOP_Y = 1455                        # テロップのかたまりの中心（2行でも下の黒い帯の上に収まる）
# 字と画像の幅の上限。スマホ（9:19.5）の Shorts は上下を埋めて左右を約 95px ずつ切るので、見える幅は約 886px
SAFE = 840


def decode(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-af', f'atempo={SPEED}', '-ar', str(SR), '-ac', '1', '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(x * x, axis=-1)) + 1e-9)


def calm(v):
    """間の小さな「サー」を、なめらかに 30 dB 下げる。
    仕上げで約 19 dB 上げるので、間の雑音（-50 dB 前後）が聞こえ、declick.py が間の中を 0 にした所で
    20〜80ms だけ急に消えてまた鳴り、汚く聞こえる。
    間ごと下げると、0 の所も下げた間の中に入る。声の頭と終わりを削らないよう、-45 dB より大きい所の前後 20ms は下げない。"""
    hop = SR // 100
    n = len(v) // hop
    quiet = db(v[: n * hop].reshape(n, hop)) < -45
    near = np.convolve((~quiet).astype(float), np.ones(5), mode='same') > 0
    g = np.repeat(np.where(quiet & ~near, 0.03, 1.0), hop)
    g = np.pad(g, (0, len(v) - len(g)), mode='edge')
    k = int(0.015 * SR)
    return (v * np.convolve(g, np.ones(k) / k, mode='same')).astype(np.float32)


def voice(scenes):
    """場面の声をつなぎ（場面の間は詰める）、声と場面ごとの (始まり, 終わり) の秒を返す。
    声は1回ごとに大きさがぶれる（5 dB ほどずれることがある）ので、場面ごとに、声の出ている所（50ms ごと、-45 dB より大きい所）の
    大きさの中央を、全場面の中央にそろえる（±6 dB まで）。端は 10ms で上げ下げする（息の途中で切れた場面の終わりが「プツッ」と鳴る）"""
    voices = [decode(f"audio/{sc['id']}.wav") for sc in scenes]
    frames50 = [db(v[: len(v) // (SR // 20) * (SR // 20)].reshape(-1, SR // 20)) for v in voices]
    levels = [np.median(x[x > -45]) for x in frames50]
    fade = int(0.01 * SR)
    parts, spans, t = [np.zeros(int(LEAD * SR), np.float32)], [], LEAD
    for v, lv in zip(voices, levels):
        v = calm((v * 10 ** (np.clip(np.median(levels) - lv, -6, 6) / 20)).astype(np.float32))
        v[:fade] *= np.linspace(0, 1, fade)
        v[-fade:] *= np.linspace(1, 0, fade)
        spans.append((t, t + len(v) / SR))
        parts += [v, np.zeros(int(GAP * SR), np.float32)]
        t += len(v) / SR + GAP
    return np.concatenate(parts[:-1] + [np.zeros(int(TAIL * SR), np.float32)]), spans


def telops(scenes, spans, total):
    """テロップごとの (始まり, 終わり, テロップの文, 立ち絵)。
    場面の声を聞き取った字の時刻（words.py）を、かなで突き合わせ、
    次のテロップの最初の音が始まる所で切り替える（読む長さの割合で分けると、0.5秒ほどずれる所が出る）。
    立ち絵（script.json の pose）は、場面に1つ書くか、テロップごとの並びで書く。無ければ base"""
    words = json.load(open('audio/words.json'))
    out = []
    for k, (sc, (a, b)) in enumerate(zip(scenes, spans)):
        heard, times = heard_kana(words[sc['id']], a, SPEED)  # 聞き取ったかなと、1字ごとの始まり（速さを変えた動画の上の秒）
        said = [kana(c) for c in sc['telop']]
        ends = np.cumsum([len(x) for x in said])[:-1]
        m = difflib.SequenceMatcher(None, ''.join(said), heard, autojunk=False)
        pairs = [(blk.a + i, blk.b + i) for blk in m.get_matching_blocks() for i in range(blk.size)]
        snapped = []
        for c in ends:
            # 次のテロップの頭の字に当たる、聞き取った字（無ければ、その後で最初に当たった字）
            j = next((hb for ha, hb in pairs if ha >= c), len(heard) - 1)
            snapped.append(times[j])
        end = spans[k + 1][0] if k + 1 < len(spans) else total
        edges = [a] + snapped + [end]
        poses = sc.get('pose', 'base')
        poses = poses if isinstance(poses, list) else [poses] * len(sc['telop'])
        assert len(poses) == len(sc['telop']), f"{sc['id']}：pose の数がテロップの数と違う"
        out += [(s, e, c, p) for c, s, e, p in zip(sc['telop'], edges, edges[1:], poses)]
    return out


def mouth(v):
    """コマごとの口（0 閉じ・1 半開き・2 開き）。声の出ている所の大きさの 30%・65% を境にする。1コマだけの開け閉めは前に合わせる"""
    n = math.ceil(len(v) / SR * FPS)
    spf = SR / FPS
    fr = np.array([db(v[int(i * spf):int((i + 1) * spf)]) if int(i * spf) < len(v) else -120 for i in range(n)])
    voiced = fr[fr > -45]
    m = np.digitize(fr, [np.percentile(voiced, 30), np.percentile(voiced, 65)])
    for i in range(1, n - 1):
        if m[i] != m[i - 1] and m[i] != m[i + 1]:
            m[i] = m[i - 1]
    return m


def write(v, tl, m, frame_at):
    """out/telops.json を書き、--still <秒> ならそのコマを out/still.png に、無ければ audio/voice-x<速さ>.wav と out/render.mp4 を書く"""
    json.dump([{'text': c, 'start': round(s, 2), 'end': round(e, 2), 'pose': p} for s, e, c, p in tl],
              open('out/telops.json', 'w'), ensure_ascii=False)
    n = len(m)
    if '--still' in sys.argv:
        t = float(sys.argv[sys.argv.index('--still') + 1])
        frame_at(min(int(t * FPS), n - 1)).save('out/still.png')
        print('out/still.png')
        sys.exit()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', '-ac', '2', f'audio/voice-x{SPEED:g}.wav'],
                   input=v.tobytes(), check=True)
    # 色は BT.709 で作って札も付ける。ffmpeg の既定は札なしの BT.601 で、札の無い HD の動画は BT.709 として読まれることが多く、赤と黄が橙に寄る。
    # 札は setparams でコマに付ける（-color_primaries・-color_trc を出力に書いただけでは、H.264 の札が「不明」のままになる）
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                            '-vf', 'scale=out_color_matrix=bt709:out_range=tv,'
                                   'setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv',
                            '-c:v', 'libx264', '-crf', '14', '-preset', 'fast', '-pix_fmt', 'yuv420p', 'out/render.mp4'], stdin=subprocess.PIPE)
    for i in range(n):
        enc.stdin.write(frame_at(i).tobytes())
    enc.stdin.close()
    enc.wait()
    print(f'out/render.mp4: {len(v) / SR:.2f}s, {n} コマ, テロップ {len(tl)}, 口 閉/半/開 {np.bincount(m, minlength=3).tolist()}, 開け閉め {int(np.sum(m[1:] != m[:-1]))} 回')
