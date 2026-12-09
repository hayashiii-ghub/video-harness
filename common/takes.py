# 丸ごと生成を split.py で切った声（audio/takes/<id>-<回>.wav）から、場面ごとに使う回を決め、audio/<id>.wav に写す（Shorts の型で使う）。
#   uv run -q --with mlx-whisper --with pykakasi --with praat-parselmouth --with numpy --with scipy python -I takes.py [基準の wav]
# 決め方：
# - 場面の問題：読み違い（聞き取りのかなの一致が、その場面でいちばん良い回より 0.03 以上低い）、
#   上ずり（200〜350 Hz が 0.2 秒以上続く。ふつうは 105〜130 Hz）、声の終わりのあとに離れて出る雑音。
#   一致を「いちばん良い回と比べる」のは、名前のように whisper がどの回でも聞き違える言葉があるため。
#   名前：環境変数 VOICE_NAME（呼ばれる名前のひらがな）を渡すと、読み上げ文に「<名前>さん」がある場面で、聞き取りの名前の所が近くないか、
#   「さん」が抜けた回を問題にする（名前だけのずれは、一致の差が 0.03 に届かないので、別に見る）。
#   英字：テロップの英字の言葉（yomi.py の読みの表にある物）が聞き取りに無い回を問題にする。英字の読み違い（MCP を「エーピーアイ」など）は、
#   ほかの言葉が合っていると一致が高いまま通るので、別に見る。
# - 土台の回：問題の場面が少ない回。同じなら、基準の wav（公開した動画の丸ごとの声）に音色と上下の幅が近い回。
#   基準を渡さないときは、上ずりの秒の合計が少ない回。場面ごとに回を混ぜすぎると、声の調子が飛んで、全体が不自然に聞こえる。
# - 土台の回で問題がある場面だけ、問題の無い回に替える。どの回にも問題があれば、いちばんましな回にして「読み直し」に出す
#   読み違い・名前・英字（言葉が抜けるとテロップと合わない）は、上ずりより悪いとみる
#   （その場面だけ読み上げ文の読点を抜いて、node tts.mjs <id> で読み直すと直ることが多い）。
# 聞き取りは audio/takes/heard.json に残す（作り直した wav だけ聞き直す）。
import difflib
import glob
import json
import os
import re
import shutil
import sys
import wave

import mlx_whisper
import numpy as np
import parselmouth

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yomi import kana  # noqa: E402

MATCH_GAP, HIGH_SEC = 0.03, 0.2
NAME, NAME_MIN = os.environ.get('VOICE_NAME', ''), 0.75
db = lambda x: 20 * np.log10(np.sqrt(np.mean(x * x, axis=-1)) + 1e-12)


def load(p):
    with wave.open(p) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32768, w.getframerate()


def high_run(p):
    """200〜350 Hz が続くいちばん長い所（秒）。450 Hz を超える短い所は、低い倍音が弱い所を Praat が読み違えた物なので数えない。"""
    f = parselmouth.Sound(p).to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=600).selected_array['frequency']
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
    """声が終わって静かになったあとに、平らな雑音が 60ms 以上続くか（「砂嵐」に聞こえる）。"""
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


def name_ok(heard):
    """聞き取りのどれかで、「さん」の前が NAME に近いか。"""
    for h in heard:
        t = re.sub(r'[\s、。,.]', '', h)
        if 'さん' not in t:
            continue
        n = re.sub(r'^(えー|ええ|え)+', '', t[:t.index('さん')])
        if difflib.SequenceMatcher(None, NAME, kana(n), autojunk=False).ratio() >= NAME_MIN:
            return True
    return False


def missing_words(telop, heard):
    """テロップの英字の言葉のうち、どの聞き取りにも（英字のままでも読みでも）出てこない物。読みの表に無い言葉は見ない。"""
    ks = [kana(h) for h in heard]
    return [w for w in sorted(set(re.findall(r'[A-Za-z][A-Za-z0-9]+', ' '.join(telop)))) if kana(w)
            and not any(w.lower() in h.lower() for h in heard) and not any(kana(w) in k for k in ks)]


if '--selftest' in sys.argv:
    assert missing_words(['{API}とか{Claude}に'], ['APIとかクロードに']) == []
    assert missing_words(['{API}を'], ['apiを']) == []
    assert missing_words(['{API}と{Claude}'], ['MPIとクロード', 'えむぴーあいとクロード']) == ['API']
    assert missing_words(['だから国は/{MCP}とか{プラグイン}'], ['だからクイーンはAPIとかプラグイン']) == ['MCP']
    assert missing_words(['だから国は/{MCP}とか{プラグイン}'], ['だから国はmcpとかプラグイン']) == []
    sys.exit(print('ok'))


def timbre(a, sr):
    """声のある所の 1/3 オクターブごとの大きさ（全体の大きさをそろえて）と、高さの上下の幅（半音、10〜90%）。"""
    h = int(0.04 * sr)
    fr = a[: len(a) // h * h].reshape(-1, h)
    lv = db(fr)
    sp = (np.abs(np.fft.rfft(fr * np.hanning(h), axis=1)) ** 2)[lv > lv.max() - 30].mean(0)
    hz = np.fft.rfftfreq(h, 1 / sr)
    edges = 125 * 2 ** (np.arange(0, 22) / 3)
    edges = edges[edges < 11500]
    bands = np.array([10 * np.log10(sp[(hz >= lo) & (hz < hi)].mean() + 1e-20) for lo, hi in zip(edges, edges[1:])])
    f = parselmouth.Sound(a, sr).to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=400).selected_array['frequency']
    f = f[f > 0]
    semis = 12 * np.log2(f / np.median(f))
    return bands - bands.mean(), np.percentile(semis, 90) - np.percentile(semis, 10)


scenes = json.load(open('script.json', encoding='utf-8'))['scenes']
cache_path = 'audio/takes/heard.json'
cache = json.load(open(cache_path, encoding='utf-8')) if os.path.exists(cache_path) else {}
labels = sorted({re.sub(r'^s\d+-', '', os.path.basename(p)[:-4]) for p in glob.glob('audio/takes/s*-*.wav')})
score = {}  # (場面, 回) → (一致, 上ずりの秒, 雑音)
heard = {}  # (場面, 回) → 聞き取り
for sc in scenes:
    said = kana(sc['tts'])
    for lb in labels:
        p = f'audio/takes/{sc["id"]}-{lb}.wav'
        if not os.path.exists(p):
            continue
        key = f'{p}@{os.path.getmtime(p)}'
        if key not in cache:
            cache[key] = [mlx_whisper.transcribe(p, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language='ja',
                                                 temperature=t)['text'].strip() for t in (0.0, 0.4)]
            json.dump(cache, open(cache_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        m = max(difflib.SequenceMatcher(None, said, kana(h), autojunk=False).ratio() for h in cache[key])
        a, sr = load(p)
        score[sc['id'], lb] = (m, high_run(p), tail_noise(a, sr))
        heard[sc['id'], lb] = cache[key]


def problems(sid, lb):
    if (sid, lb) not in score:
        return ['無い']
    m, hi, noise = score[sid, lb]
    best = max(score[sid, x][0] for x in labels if (sid, x) in score)
    sc = next(sc for sc in scenes if sc['id'] == sid)
    named, miss = bool(NAME) and NAME + 'さん' in kana(sc['tts']), missing_words(sc['telop'], heard[sid, lb])
    return ((['読み違い'] if m < best - MATCH_GAP else []) + (['名前'] if named and not name_ok(heard[sid, lb]) else [])
            + ([f'英字（{"・".join(miss)}）'] if miss else [])
            + ([f'上ずり{hi:.2f}秒'] if hi >= HIGH_SEC else []) + (['雑音'] if noise else []))


ref = timbre(*load(sys.argv[1])) if len(sys.argv) > 1 else None
rank = {}
for lb in labels:
    n = sum(bool(problems(sc['id'], lb)) for sc in scenes)
    dist, note = 0.0, ''
    if ref:
        a = np.concatenate([load(f'audio/takes/{sc["id"]}-{lb}.wav')[0] for sc in scenes if (sc['id'], lb) in score])
        bands, rng = timbre(a, load(sys.argv[1])[1])
        dist = np.sqrt(np.mean((bands - ref[0]) ** 2)) + abs(rng - ref[1])
        note = f'、基準との差 {dist:.1f}（上下の幅 {rng:.1f} 半音、基準 {ref[1]:.1f}）'
    rank[lb] = (n, dist, sum(score[sc['id'], lb][1] for sc in scenes if (sc['id'], lb) in score))
    print(f'{lb}: 問題の場面 {n}{note}')
base = min(labels, key=lambda lb: rank[lb])

picks, redo = {}, []
for sc in scenes:
    sid = sc['id']
    pick = base
    if problems(sid, base):
        ok = [lb for lb in labels if not problems(sid, lb)]
        if ok:
            pick = max(ok, key=lambda lb: score[sid, lb][0])
        else:
            pick = min((lb for lb in labels if (sid, lb) in score),
                       key=lambda lb: (any(x in ('読み違い', '名前') or x.startswith('英字') for x in problems(sid, lb)), len(problems(sid, lb)),
                                       score[sid, lb][1], -score[sid, lb][0]))
            redo.append(sid)
    picks[sid] = pick
    shutil.copy2(f'audio/takes/{sid}-{pick}.wav', f'audio/{sid}.wav')
    row = '  '.join(f'{lb} {score[sid, lb][0]:.2f}/{score[sid, lb][1]:.2f}s' + ('雑' if score[sid, lb][2] else '')
                    for lb in labels if (sid, lb) in score)
    print(f'{sid:4s} → {pick}{"（読み直し）" if sid in redo else ""}  ｜一致/上ずり：{row}' +
          (f'  ｜土台の問題：{"・".join(problems(sid, base))}' if pick != base else ''))
json.dump(picks, open('audio/takes/picks.json', 'w'), indent=1)
print(f'土台 {base}。替えた場面 {sum(p != base for p in picks.values())}。' + (f'読み直し：{" ".join(redo)}' if redo else '読み直しは無し'))
