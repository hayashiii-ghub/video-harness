# 書き出した動画の音を、元の PCM（audio/mix.wav）から入れ直し、YouTube 向け（-11 LUFS、トゥルーピーク -1 dBTP 以下）にそろえる。
#   uv run -q --with numpy python -I finish.py out/<名前>.mp4 out/render.mp4=audio/mix.wav
# 実写などを前後につなぐときは、部品を順に並べる（映像=音。音を書かない部品は、その動画の音を使う）。部品はどれも同じ大きさ・30fps にしておく。
#   uv run -q --with numpy python -I finish.py out/<名前>.mp4 out/intro.mp4 out/render.mp4=audio/mix.wav
# 部品の音だけに処理をかけるときは、# のあとに ffmpeg の音のフィルタを書く（映像=音#フィルタ、映像#フィルタ）。
# 例：画面収録の小さい声を、コンプレッサーで山を抑えてから上げる（作り手に「音が小さい」と言われて上げた）。
# 画面収録の音は頭から読むので、型の道具で、頭から0秒で切らずに作った部品にだけ使える
#   uv run -q --with numpy python -I finish.py out/<名前>.mp4 \
#     'out/intro.mp4=in/intro.mov#highpass=f=70,acompressor=threshold=-26dB:ratio=4:attack=5:release=150:knee=4,volume=15.5dB,alimiter=limit=0.84:level=disabled:latency=1' \
#     out/render.mp4=audio/mix.wav out/outro.mp4=out/outro.wav
# HyperFrames の書き出しの AAC は、mix.wav より山が 2.4 dB 高く（+0.96 dBTP）、21ms 遅れていた。
# そのため音は元の PCM からつなぎ、AAC にするのは最後の1回だけにする。
import json
import os
import re
import subprocess
import sys

import numpy as np

FPS, SR = 30, 48000
TARGET = -11.0  # LUFS。-14 だとほかの Shorts より小さく聞こえた（作り手が聞き比べた）。YouTube は大きい動画を下げるだけなので、上げすぎても損はない
CEIL = -1.5  # dBFS。リミッターの天井。-1 より余裕をとる
RAW = ['-f', 'f32le', '-ac', '2', '-ar', str(SR)]


def ff(args, data=None):
    return subprocess.run(['ffmpeg', '-hide_banner', '-nostats', *args], input=data, capture_output=True, check=True)


def pcm(src, af):
    # 音を映像の 0 秒にそろえて読む（画面収録は音が少し遅れて始まることがある）
    out = ff(['-i', src, '-vn', '-af', f'aresample={SR}:async=1:first_pts=0' + (f',{af}' if af else ''), *RAW, '-'])
    return np.frombuffer(out.stdout, np.float32).reshape(-1, 2)


def fit(x, n):
    return x[:n] if len(x) >= n else np.pad(x, ((0, n - len(x)), (0, 0)))


def measure(args, data=None):
    err = ff([*args, '-af', 'ebur128=peak=true', '-f', 'null', '-'], data).stderr.decode()
    s = err[err.rindex('Summary:'):]
    return float(re.search(r'I:\s+(-?[\d.]+) LUFS', s)[1]), float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', s)[1])


def level(x, gain):
    # 4倍に上げてから山を抑える（サンプルの間の山＝トゥルーピークも抑えるため）。alimiter の先読みの遅れは latency=1 で戻す
    af = (f'volume={gain:.3f}dB,aresample=192000,alimiter=limit={10 ** (CEIL / 20):.4f}:attack=1:release=60'
          f':level=disabled:latency=1,aresample={SR}')
    return fit(np.frombuffer(ff([*RAW, '-i', '-', '-af', af, *RAW, '-'], x.tobytes()).stdout, np.float32).reshape(-1, 2), len(x))


if __name__ == '__main__':
    out, videos, audio = sys.argv[1], [], []
    for arg in sys.argv[2:]:
        # フィルタの中にも = があるので、先に # で分ける
        head, _, af = arg.partition('#')
        video, _, src = head.partition('=')
        # 長さは部品ごとのコマの速さで出す（iPhone の実写は 24fps。30 で割ると音が短く切られた）
        st = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=nb_frames,r_frame_rate', '-of', 'json', video],
                                       capture_output=True, text=True, check=True).stdout)['streams'][0]
        num, den = map(int, st['r_frame_rate'].split('/'))
        n = int(st['nb_frames'])
        a = pcm(src or video, af)
        print(f'{video}: {n} コマ（{n * den / num:.3f}s）、音 {len(a) / SR:.3f}s')
        videos.append(video)
        audio.append(fit(a, n * SR * den // num))
    x = np.concatenate(audio)

    i0, p0 = measure(RAW + ['-i', '-'], x.tobytes())
    gain = TARGET - i0
    for _ in range(3):  # リミッターで少し下がる分を足し直す
        y = level(x, gain)
        i1, p1 = measure(RAW + ['-i', '-'], y.tobytes())
        if abs(i1 - TARGET) < 0.05:
            break
        gain += TARGET - i1
    print(f'音 {i0:.2f} LUFS / {p0:.2f} dBTP -> {i1:.2f} LUFS / {p1:.2f} dBTP（{gain:+.2f} dB）')

    wav = out + '.wav'
    ff([*RAW, '-i', '-', '-c:a', 'pcm_f32le', '-y', wav], y.tobytes())
    inputs = [arg for video in videos for arg in ('-i', video)]
    if len(videos) == 1:
        vid = ['-map', '0:v', '-c:v', 'copy']  # 絵は書き出しのまま
    else:
        graph = ';'.join(f'[{k}:v]fps={FPS},setsar=1,format=yuv420p[v{k}]' for k in range(len(videos)))
        graph += ';' + ''.join(f'[v{k}]' for k in range(len(videos))) + f'concat=n={len(videos)}:v=1:a=0[v]'
        vid = ['-filter_complex', graph, '-map', '[v]', '-c:v', 'libx264', '-crf', '18', '-preset', 'medium']
    # AAC は Mac の AudioToolbox（aac_at）で作る。ffmpeg 標準の aac は、ところによって山が 1.35 dB 上がった（aac_at は 0.05 dB 以下）
    ff([*inputs, '-i', wav, *vid, '-map', f'{len(videos)}:a', '-c:a', 'aac_at', '-b:a', '320k', '-movflags', '+faststart', '-y', out])
    os.remove(wav)
    i2, p2 = measure(['-i', out, '-vn'])
    print(f'{out}: {len(y) / SR:.2f}s、{i2:.1f} LUFS / {p2:.1f} dBTP（AAC にしたあと）')
