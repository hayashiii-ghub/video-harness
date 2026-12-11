# 台本・テロップの文と、聞き取った文（asr.py）を、読みのひらがなで突き合わせる（縦の Shorts の shorts.py・split.py、録画を塊に分ける chunks.py で使う）。
# python -I では作業フォルダが import の先に入らないので、使う側で sys.path に足してから import する。
import re

import pykakasi

KKS = pykakasi.kakasi()

# テロップの英字と数字の読み（声と突き合わせるため。長い物から置き換える）
YOMI = {'Chrome': 'クローム', 'CSS': 'シーエスエス',
        'Codex CLI': 'コーデックスシーエルアイ', 'Claude Code': 'クロードコード', 'Codex': 'コーデックス', 'CLI': 'シーエルアイ', 'Claude': 'クロード',
        'Cursor': 'カーソル', 'iPhone': 'アイフォン', 'Mac': 'マック', 'UI': 'ユーアイ', 'AI': 'エーアイ', '%': 'パーセント',
        'CC': 'シーシー', 'cc': 'シーシー', '一文字': 'イチモジ',
        '5.5': 'ゴーテンゴ', '3.8': 'サンテンハチ', 'Opus': 'オーパス', 'Gemini': 'ジェミニ', 'Flash': 'フラッシュ', 'TTS': 'ティーティーエス',
        'agy': 'エージーワイ', 'Antigravity': 'アンチグラビティ', 'Google': 'グーグル', 'Pro': 'プロ', 'GitHub': 'ギットハブ', 'M5': 'エムファイブ',
        'MacBook': 'マックブック', 'GB': 'ギガ', 'Drive': 'ドライブ', 'Muse': 'ミューズ', 'Grok': 'グロック', 'Bot': 'ボット', 'X': 'トゥイッター', 'IP': 'アイピー',
        'nginx': 'エンジンエックス', 'Nginx': 'エンジンエックス', 'NGINX': 'エンジンエックス', 'NGINX2Root': 'エンジンエックストゥールート',
        'Cloudflare': 'クラウドフレア', 'VPS': 'ブイピーエス', 'Docker': 'ドッカー', 'Ubuntu': 'ウブントゥ', 'Debian': 'デビアン',
        'HTTP／2': 'エイチティーティーピーツー', 'HTTP2': 'エイチティーティーピーツー', 'http2': 'エイチティーティーピーツー',
        'Desktop': 'デスクトップ', 'Sandboxes': 'サンドボックス', 'Sandbox': 'サンドボックス', 'sandbox': 'サンドボックス',
        'ChatGPT': 'チャットジーピーティー', 'GPT': 'ジーピーティー', 'YouTube': 'ユーチューブ', 'Meta': 'メタ', 'dots': 'ドッツ', 'Duet': 'デュエット', 'Projects': 'プロジェクツ',
        'Anthropic': 'アンソロピック', 'IT': 'アイティー', 'DGX': 'ディージーエックス', 'Spark': 'スパーク', 'DeepSeek': 'ディープシーク', 'Deepseek': 'ディープシーク', 'V4.1': 'ブイヨンテンイチ',
        'Herdr': 'ハーダー', 'Harder': 'ハーダー', 'T3': 'ティースリー', 'Orca': 'オルカ', 'SSH': 'エスエスエイチ', 'Linux': 'リナックス', 'worktree': 'ワークツリー', 'diff': 'ディフ', 'Code': 'コード',
        'Apple': 'アップル', 'iCloud': 'アイクラウド', '1Password': 'ワンパスワード', 'OpenAI': 'オープンエーアイ', 'Excel': 'エクセル', 'CEO': 'シーイーオー', 'NVIDIA': 'エヌビディア', 'Qwen': 'クウェン', 'API': 'エーピーアイ', 'Remote': 'リモート', 'Control': 'コントロール', 'MCP': 'エムシーピー', 'Web': 'ウェブ', 'Slop': 'スロップ', 'LP': 'エルピー', 'Spotify': 'スポティファイ'}  # 読み違える英字はここに足す（繰り返し出る言葉だけ）。pykakasi は「一文字」を「ひともじ」と読む


def number(m):
    # 0〜9999 を漢数字に（20 → 二十、11 → 十一、100 → 百）。pykakasi は算用数字を読みに直さない。1万以上は桁ごとに読む
    n = int(m.group())
    if n == 0 or n > 9999:
        return ''.join('零一二三四五六七八九'[int(c)] for c in m.group())
    s = ''
    for d, u in zip(f'{n:04d}', '千百十'):
        s += ('一二三四五六七八九'[int(d) - 1] if d > '1' else '') + u if d != '0' else ''
    return s + ('一二三四五六七八九'[n % 10 - 1] if n % 10 else '')


assert [number(re.match(r'\d+', x)) for x in ('0', '11', '20', '100', '1517', '18')] == ['零', '十一', '二十', '百', '千五百十七', '十八']


def kana(text):
    # テロップの文と聞き取った文を、読みのひらがなで突き合わせる（「ひと言」と「一言」、「UI」と「ユーアイ」をそろえる）
    # テロップだけに付ける「（笑）」は声に無いので読まない
    return heard_kana([{'w': re.sub(r'[!{}/]|（笑）', '', text), 's': 0, 'e': 0}], 0)[0]


def subst(chars, ct, pat, rep):
    # pat を rep に置き換え、1字ごとの時刻も、置き換えた長さに合わせて割り直す
    out, ot, i = '', [], 0
    for m in re.finditer(pat, chars):
        s, e = m.span()
        r = rep(m) if callable(rep) else rep
        out += chars[i:s] + r
        ot += ct[i:s] + [ct[s] + (ct[e - 1] - ct[s]) * k / max(len(r), 1) for k in range(len(r))]
        i = e
    return out + chars[i:], ot + ct[i:]


def heard_kana(ws, a, speed=1.0):
    """聞き取った言葉を場面の文としてまとめて読み、ひらがな1字ごとの始まり（動画の秒）を付ける。
    聞き取りは漢字を1字ずつ返す（「地」「味」）ので、1字ずつ読むと「ち」「み」になって、テロップの「じみ」と合わず、
    切り替えが次の字まで遅れた（0.1〜0.2秒）。"""
    chars, ct = '', []
    for w in ws:
        n = len(w['w'])
        chars += w['w']
        ct += [a + (w['s'] + (w['e'] - w['s']) * i / max(n, 1)) / speed for i in range(n)]
    for k, v in sorted(YOMI.items(), key=lambda x: -len(x[0])):
        chars, ct = subst(chars, ct, re.escape(k), v)
    chars, ct = subst(chars, ct, r'\d+', number)
    heard, times, pos = '', [], 0
    for item in KKS.convert(chars):
        o, h = item['orig'], item['hira']
        for j, ch in enumerate(h):
            if re.match(r'[ぁ-ゖー]', ch):
                heard += ch
                times.append(ct[min(pos + j * len(o) // max(len(h), 1), len(ct) - 1)])
        pos += len(o)
    return heard, times
