---
name: voice
description: 声を作る・選ぶ・読み直すとき、声の終わりの雑音やクリックを直すとき、声の複製を作り直すときに読む。Gemini TTS の渡し方、Shorts の丸ごと生成（whole→split→takes）、長尺のまとめ読み。
---

# 声を作る・直す

声は Gemini TTS で作る（ほかの声を使う型は、型の README と AGENTS.md の手順）。鍵と声の ID の決まりは AGENTS.md にある。道具は作業フォルダで、`GEMINI_API_KEY=… node …` のように鍵を前に付けて動かす。道具の細かい使い方は、それぞれの頭にある。

## 渡し方

- 読み上げ文だけを渡す。指示文を前に付けると、それも読み上げる。
- 声（`voice`）と声のモデル（`model`）は script.json に書く（型によって書く所が違う。型の AGENTS.md）。
- 作り手の声の複製を使うときは voice を空にする。道具（`tts.mjs`・`gen-batch.mjs`）が、作業フォルダの `assets/voice/replicated-voice.json` から ID を読む。
- 声のモデルは1日に読ませられる回数に上限がある。場面ごとに頼まず、まとめて読ませる（下の2つの手順）。

## 声を選ぶ

`node tts.mjs --voices Charon,Orus` で、声ごとに `audio/voices/<声>.wav` ができる。

## Shorts

台本の全文を1回で読ませる丸ごと生成を3本作り、場面に切って、場面ごとにどの回を使うか決める（1本だけにした試し〔8本〕は、場面ごとの読み直しが増えて回数が減らず〔1本あたり約3.6回、3本は約3.4回〕、引っかかったまま残る場面も多かった）。道具は `common/` の whole.py・split.py・takes.py（作業フォルダには直下に写る）。基準の声は型の `assets/voice/` に置いた、前に公開した回の丸ごとの声（無ければ渡さなくてよい）。お便りで呼ばれる名前があれば、`VOICE_NAME=<ひらがな>` を付けて takes.py を動かすと、名前の読み違いも見る。

```sh
python3 -I whole.py                                  # 全文を1場面にした whole/ を作る
cd whole && for k in 1 2 3; do GEMINI_API_KEY=… node tts.mjs all && cp audio/all.wav audio/takes/all-$k.wav; done && cd ..
mkdir -p audio/takes
for k in 1 2 3; do uv run -q --with mlx-whisper --with pykakasi --with numpy python -I split.py . whole/audio/takes/all-$k.wav w$k; done
uv run -q --with mlx-whisper --with pykakasi --with praat-parselmouth --with numpy --with scipy python -I takes.py assets/voice/<基準の声>.wav
uv run -q --with numpy python -I declick.py
GAP=0.15 uv run -q --with numpy python -I cut-gaps.py
```

- `takes.py` は、土台の回を1本決め、読み違い・上ずり・雑音のある場面だけほかの回に替えて `audio/<id>.wav` に写す。決め方は `takes.py` の頭。回を混ぜすぎると声の調子が飛ぶ。
- 「読み直し」に出た場面は、その場面の読み上げ文の読点を抜いて `node tts.mjs <id>` で読み直し、`takes.py` をもう一度。
- 最後は作り手が聞いて決める。続き（テロップ・書き出し）は型の README。

## 長尺

章の中で続く場面をまとめて読ませ、場面ごとに切る。

```sh
GEMINI_API_KEY=… node gen-batch.mjs   # 声の無い場面を audio/batch/<最初>__<最後>.wav に
for f in audio/batch/*.wav; do uv run -q --with numpy --with mlx-whisper --with pykakasi python -I split-batch.py "$f"; done
uv run -q --with numpy --with mlx-whisper --with pykakasi python -I check-audio.py
uv run -q --with numpy python -I declick.py
uv run -q --with numpy python -I cut-gaps.py
```

- 初めは batch を全部切る。読ませ直したあとは、新しくできた batch だけ切る（古い batch を切ると、直した声が元に戻る）。
- `check-audio.py` が出した場面は、`audio/<id>.wav` と、あれば `audio/batch/<id>__<id>.wav` を消し、`node gen-batch.mjs <id>` で読ませ直して、`split-batch.py audio/batch/<id>__<id>.wav` で切る。

## 雑音とクリック

- 作り手の声の複製は、言い出し前の間に「っちっ」というクリックを入れる。`declick.py` で、`cut-gaps.py` より先に消す（クリックが間を割ると、間を詰められない）。
- 声を作ったら、各場面の声の終わりに雑音がないか確かめる。最後の 0.3 秒の雑音が「砂嵐」に聞こえたことがある。長尺は `check-audio.py`、Shorts は `takes.py` が、声の終わりのあとの雑音を見る。

## 声の複製を作り直す

ID が無いときか、期限が切れたときだけ行う。手順は `common/replicate-voice.mjs` の頭。元の録音は保管先に置き、Git に入れない。

リポジトリに ID を置くのは、リポジトリが非公開のときだけ。公開・共有するときは、ファイルを消すだけでは履歴に残るので、履歴から消すか、Gemini 側で複製を消して作り直す。
