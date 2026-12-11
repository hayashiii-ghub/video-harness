---
name: voice
description: 声を作る・選ぶ・読み直すとき、声の終わりの雑音やクリックを直すとき、声の複製を作り直すときに読む。Gemini TTS の渡し方、Shorts の丸ごと生成（whole→split→Neon が聞いて場面ごとに選ぶ）、長尺のまとめ読み。
---

# 声を作る・直す

声は Gemini TTS で作る（ほかの声を使う型は、型の README と AGENTS.md の手順）。鍵と声の ID の決まりは AGENTS.md にある。道具は作業フォルダで、`GEMINI_API_KEY=… node …` のように鍵を前に付けて動かす。キーチェーンに置いた鍵は `security find-generic-password -s GEMINI_API_KEY -w` で読む。道具の細かい使い方は、それぞれの頭にある。

## 渡し方

- 読み上げ文だけを渡す。指示文を前に付けると、それも読み上げる。
- 声（`voice`）と声のモデル（`model`）は script.json に書く（型によって書く所が違う。型の AGENTS.md）。
- 作り手の声の複製を使うときは voice を空にする。道具（`tts.mjs`・`gen-batch.mjs`）が、作業フォルダの `assets/voice/replicated-voice.json` から ID を読む。
- 声のモデルは1日に読ませられる回数に上限がある。場面ごとに頼まず、まとめて読ませる（下の2つの手順）。

## 声を選ぶ

`node tts.mjs --voices Charon,Orus` で、声ごとに `audio/voices/<声>.wav` ができる。

## Shorts

台本の全文を1回で読ませ（丸ごと生成）、機械が場面に切る。Neon が聞いて場面ごとに使う声を選び、どれもだめな場面があるときだけ、丸ごともう1本作る。道具は `common/` の whole.py・split.py・check-audio.py。

```sh
python3 -I whole.py && mkdir -p audio/takes                                                 # 全文を1場面にした whole/ を作る
(cd whole && GEMINI_API_KEY=… node tts.mjs all && cp audio/all.wav audio/takes/all-1.wav)
uv run -q --with pykakasi --with numpy python -I split.py . whole/audio/takes/all-1.wav w1   # audio/takes/<id>-w1.wav
uv run -q --with numpy --with praat-parselmouth python -I check-audio.py --take w1 > audio/takes/check-w1.txt   # 機械の下見
```

1. 下のひな形で Neon に聞かせる（立て方は skill の `write-script`）。答えは `common/ask.sh answer <block> json > <作業フォルダ>/audio/takes/picks.json` で置く。
2. `redo` があれば、丸ごともう1本作る（上の3行の `1`・`w1` を `2`・`w2` にする）。同じ Neon に、今ある本を全部聞いて選び直してもらう。3本目の前には、`redo` の場面の読み上げ文の書き方（かな・読点）を直して `whole.py` からやり直す。`sure` が false の場面（Neon が聞き分けに自信が無い場面）は、次の本を作る前に作り手に聞く。3本でも `redo` が残れば、作り手に聞く。
3. 選んだ声を写す：`python3 -I -c "import json, shutil; [shutil.copy2(f'audio/takes/{i}-{t}.wav', f'audio/{i}.wav') for i, t in json.load(open('audio/takes/picks.json'))['pick'].items()]"`
4. `declick.py` → `cut-gaps.py`（`GAP=0.15`）。
5. 名前を呼ぶ所（冒頭のあいさつなど）は、作り手に耳で確かめてもらう。最後は作り手が聞いて決める。続き（テロップ・書き出し）は型の README。

Neon に頼む文（`<>` を埋める。基準の声は型の `assets/voice/` に置いた、前に公開した回の丸ごとの声。基準の声が無い型は、その文を外す）：

```
<型> 型（formats/<型>/AGENTS.md）の Shorts の声を聞いて、場面ごとに使う声を選んでほしい。
<作業フォルダ>/audio/takes/<id>-w1.wav（1本目）〜 は、台本の全文を1回で読ませた声（丸ごと）を、機械が場面ごとに切った物。今あるのは <w1>。台本は同じフォルダの script.json の scenes（id と tts が読み上げ文）。
場面の順に聞いて、場面ごとに使う本を選ぶ。だめな声：読み違い・読み飛ばし・言葉の足し、不自然な読み（アクセント・間・抑揚）、上ずり、声のあとの雑音、前後の場面と声の調子（大きさ・高さ・勢い）がつながらない。声の調子は、基準の声 <基準の wav> に近いのがよい。本を混ぜるほど調子が飛ぶので、同じ本で済む所は同じ本にする。気にならない程度の物は、だめにしない。どの本もだめな場面は redo に入れ、聞き分けに自信が無いときは sure を false にする。
機械の下見は、同じフォルダの check-<本>.txt（当てにしすぎないで、音を聞いて決める）。

答えは次の形の JSON を1つのコードブロックで書く（説明はそのあと）。ファイルは書かない。
{"pick": {"s1": "w1", "s2": "w1"}, "redo": [{"id": "s3", "why": "…", "sure": true}]}
```

## 長尺

章の中で続く場面をまとめて読ませ、場面ごとに切る。

```sh
GEMINI_API_KEY=… node gen-batch.mjs   # 声の無い場面を audio/batch/<最初>__<最後>.wav に
for f in audio/batch/*.wav; do uv run -q --with numpy --with pykakasi python -I split-batch.py "$f"; done
uv run -q --with numpy --with praat-parselmouth python -I check-audio.py   # 機械の下見
uv run -q --with numpy python -I declick.py
uv run -q --with numpy python -I cut-gaps.py
```

- 初めは batch を全部切る。読ませ直したあとは、新しくできた batch だけ切る（古い batch を切ると、直した声が元に戻る）。
- 機械の下見を添えて Neon に聞かせ、読み直す場面を `{"redo": [{"id": "…", "why": "…"}]}` で答えてもらう（だめな声の決まりは Shorts のひな形と同じ）。`redo` の場面は、`audio/<id>.wav` と、あれば `audio/batch/<id>__<id>.wav` を消し、`node gen-batch.mjs <id>` で読ませ直して、`split-batch.py audio/batch/<id>__<id>.wav` で切る。

## 雑音とクリック

- 作り手の声の複製は、言い出し前の間に「っちっ」というクリックを入れる。`declick.py` で、`cut-gaps.py` より先に消す（クリックが間を割ると、間を詰められない）。
- 声を作ったら、各場面の声の終わりに雑音がないか確かめる。`check-audio.py` が、声の終わりのあとの雑音を見る。

## 声の複製を作り直す

ID が無いときか、期限が切れたときだけ行う。手順は `common/replicate-voice.mjs` の頭。元の録音は保管先に置き、Git に入れない。

リポジトリに ID を置くのは、リポジトリが非公開のときだけ。公開・共有するときは、ファイルを消すだけでは履歴に残るので、履歴から消すか、Gemini 側で複製を消して作り直す。
