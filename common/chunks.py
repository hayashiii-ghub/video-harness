# 録画や声を、無音で塊に分けて番号を付ける。Neon は塊を聞いて番号で答え（捨てる塊・字幕）、機械は塊の間の無音で切る。
# Neon の秒は 0.5 秒ほどずれ、聞き取り（asr.py）の秒は言い直しや書き落としの所で崩れるので、どちらも切る所には使わない。
#   uv run -q --with numpy --with pykakasi python -I chunks.py <録画か声> <出す所>
#       … <出す所>/all.wav（全体）・001.wav…（塊ごと。前後に 0.1 秒の余白）・chunks.txt（番号・秒・聞き取りの字）・chunks.json
#   uv run -q --with numpy --with pykakasi python -I chunks.py ranges <出す所>
#       … Neon の答え <出す所>/neon.json の、捨てない塊をつないだ区間（秒）。捨てた塊と、長い間（相手が話している所）で分ける
# 字幕の時刻は place()：塊の頭と終わりはそのまま、塊の中の区切りだけ聞き取りの字の秒。
import difflib
import json
import os
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr  # noqa: E402
from yomi import heard_kana, kana  # noqa: E402

DB = -50     # これより小さい 10ms を無音とみる
GAP = 0.3    # これより長い無音で分ける
LONG = 2.0   # ranges で、これより長い間でも区間を分ける（相手のせりふを待っている所）
KEEP = (0.25, 0.15)  # 区間の端に残す無音（声の後, 声の前）


def runs(quiet, gap):
    """声の続く所 [[始まりのコマ, 終わりのコマ]]。gap コマより短い無音はつなぐ"""
    out = []
    for i in np.flatnonzero(~quiet):
        if out and i - out[-1][1] < gap:
            out[-1][1] = i + 1
        else:
            out.append([int(i), int(i) + 1])
    return out


def split(src, out):
    os.makedirs(out, exist_ok=True)
    wav = f'{out}/all.wav'
    # 頭のずれを edit.py が録画を読むときと同じにそろえる（秒をそのまま edit.json に使うため）
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vn', '-af', 'aresample=async=1:first_pts=0', '-ac', '1', '-ar', '16000', wav], check=True)
    w = wave.open(wav)
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    hop = 160
    lv = 20 * np.log10(np.sqrt(np.mean((a[: len(a) // hop * hop].reshape(-1, hop) / 32768) ** 2, 1)) + 1e-9)
    words = asr.words(wav)
    cs = []
    for n, (i, j) in enumerate(runs(lv < DB, GAP * 100), 1):
        s, e = i / 100, j / 100
        # 聞き取りの字の始まりは、声の立ち上がりより少し前に出ることがある
        cs.append({'n': n, 's': s, 'e': e, 'words': [x for x in words if s - 0.2 <= x['s'] < e - 0.05]})
        o = wave.open(f'{out}/{n:03d}.wav', 'wb')
        o.setnchannels(1), o.setsampwidth(2), o.setframerate(16000)
        o.writeframes(a[int(max(s - 0.1, 0) * 16000): int((e + 0.1) * 16000)].tobytes())
        o.close()
    json.dump(cs, open(f'{out}/chunks.json', 'w', encoding='utf-8'), ensure_ascii=False)
    with open(f'{out}/chunks.txt', 'w', encoding='utf-8') as f:
        f.writelines(f"{c['n']:03d}  {c['s']:8.2f}〜{c['e']:8.2f}  {''.join(x['w'] for x in c['words'])}\n" for c in cs)
    print(f'{len(cs)} 個の塊を {out} に')


def ranges(cs, drop):
    """捨てない塊をつないだ [[始まり, 終わり, [番号…]]]。端は、となりの塊との無音の中（声の後 0.25・前 0.15 秒まで）"""
    out, prev = [], None
    for c in cs:
        if c['n'] in drop:
            prev = None
            continue
        if prev and c['s'] - prev['e'] <= LONG:
            out[-1][1], out[-1][2] = c['e'], out[-1][2] + [c['n']]
        else:
            out.append([c['s'], c['e'], [c['n']]])
        prev = c
    for r in out:
        r[0], r[1] = round(max(r[0] - KEEP[1], 0), 2), round(r[1] + KEEP[0], 2)
    return out


def place(c, lines):
    """塊 c に付けた字幕の行を [(始まり, 終わり, 字)] にする。塊の頭と終わりはそのまま、行の区切りだけ聞き取りの字の秒（合う字が無ければ字数の割合）"""
    heard, times = heard_kana(c['words'], 0)
    lk = [kana(x) for x in lines]
    m = difflib.SequenceMatcher(None, ''.join(lk), heard, autojunk=False)
    at = {b.a + i: b.b + i for b in m.get_matching_blocks() for i in range(b.size)}
    cuts, pos, total = [c['s']], 0, max(len(''.join(lk)), 1)
    for k in range(1, len(lines)):
        pos += len(lk[k - 1])
        h = next((at[x] for x in range(pos, pos + len(lk[k])) if x in at), None)
        t = times[h] if h is not None else c['s'] + (c['e'] - c['s']) * pos / total
        cuts.append(min(max(t, cuts[-1]), c['e']))
    cuts.append(c['e'])
    return [(cuts[k], cuts[k + 1], lines[k]) for k in range(len(lines))]


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'ranges':
        d = sys.argv[2]
        cs, neon = json.load(open(f'{d}/chunks.json', encoding='utf-8')), json.load(open(f'{d}/neon.json', encoding='utf-8'))
        for s, e, ns in ranges(cs, set(neon['drop'])):
            print(f'[{s}, {e}]  塊 {ns[0]}〜{ns[-1]}')
        for p in neon.get('partial', []):
            print(f"一部だけ捨てたい塊 {p['n']}：{p['drop']}（機械では分けられない）")
    elif len(sys.argv) == 3:
        split(*sys.argv[1:])
    else:
        q = np.array([0, 0, 1, 0, 1, 1, 1, 0], bool)
        assert runs(q, 3) == [[0, 4], [7, 8]], runs(q, 3)
        cs = [{'n': 1, 's': 1.0, 'e': 2.0}, {'n': 2, 's': 2.5, 'e': 3.0}, {'n': 3, 's': 3.4, 'e': 4.0}, {'n': 4, 's': 9.0, 'e': 9.5}]
        assert ranges(cs, {2}) == [[0.85, 2.25, [1]], [3.25, 4.25, [3]], [8.85, 9.75, [4]]], ranges(cs, {2})
        c = {'s': 0.0, 'e': 2.0, 'words': [{'w': 'はい', 's': 0.1, 'e': 0.4}, {'w': 'そう', 's': 1.0, 'e': 1.3}, {'w': 'です', 's': 1.3, 'e': 1.6}]}
        assert place(c, ['はい', 'そうです']) == [(0.0, 1.0, 'はい'), (1.0, 2.0, 'そうです')], place(c, ['はい', 'そうです'])
        c['words'] = []  # 聞き取りが落とした塊は、字数の割合
        assert place(c, ['はい', 'そうです']) == [(0.0, 2 / 3, 'はい'), (2 / 3, 2.0, 'そうです')], place(c, ['はい', 'そうです'])
        print('ok')
