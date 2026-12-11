# 声を聞き取り、字ごとの時刻を出す（場面に切る split.py・split-batch.py、テロップの words.py、録画を塊に分ける chunks.py が使う）。
# 正しく読めたかの判定には使わない（口語を整え（「っす」→「です」）、珍しい言葉を聞き違え、「えー」を落とすことがある）。判定は Neon が聞いて行う。
# エンジンは CrispASR、モデルは Cohere Transcribe 2（gguf）。置き場所は環境変数 ASR_ENGINE・ASR_MODEL で渡す。
import json
import os
import subprocess
import tempfile

ENGINE = os.environ.get('ASR_ENGINE', '')
MODEL = os.path.expanduser(os.environ.get('ASR_MODEL', ''))


def _run(wav):
    for p in (ENGINE, MODEL):
        if not os.path.exists(p):
            raise SystemExit(f'「{p}」が無い（ASR_ENGINE に CrispASR、ASR_MODEL に Cohere Transcribe 2 の gguf の置き場所を入れる）')
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([ENGINE, '-m', MODEL, '-f', wav, '-l', 'ja', '-ojf', '-of', f'{d}/out'], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(r.stderr[-2000:])
        return json.load(open(f'{d}/out.json', encoding='utf-8'))['transcription']


def words(wav):
    """[{'w': 字, 's': 始まりの秒, 'e': 終わりの秒}]。日本語は字（トークン）ごと。句読点は入らない。"""
    return [{'w': w['text'], 's': w['offsets']['from'] / 1000, 'e': w['offsets']['to'] / 1000}
            for seg in _run(wav) for w in seg.get('words', [])]
