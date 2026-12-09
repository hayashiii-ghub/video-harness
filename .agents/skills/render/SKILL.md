---
name: render
description: 動画を書き出すとき・速さを変えるとき・仕上げで音量をそろえるとき・画面を撮って確かめるときに読む。どの型でも守る書き出しの注意、速さと画面の撮り方の探し方（型の AGENTS.md・README）、common/finish.py の使い方。
---

# 書き出す・仕上げる・画面を確かめる

書き出しの順番は、型の README のコマンドの並びに従う。ここには、どの型でも守ることを書く。

## 書き出し

- 文字の多い画面では、カメラを固定する。
- 縦の動画を図や字で組むときは、上下の端を空ける（スマホの YouTube の画面の部品に隠れる）。1画面に載せる物を減らし、一覧は声に合わせて1つずつ入れ替えて見せる。型で置き方を決めた型は、型の決まりを取る。
- HyperFrames を使う型の注意は、その型の AGENTS.md。

## 速さを変える

- 速さの値と替え方は、型の AGENTS.md と `tools/render.py` の頭にある（Shorts は、型の AGENTS.md に書いていなければ 1.1倍速。長尺で書いていない型は等倍）。声の高さは変えない。

## 仕上げ（音量）

- 書き出した動画の音は使わず、`common/finish.py` で元の音（`audio/mix.wav` など）から入れ直す。HyperFrames の書き出しの音（AAC）は、mix.wav より山が上がることがあり、21ms 遅れるから。AAC にするのは最後の1回だけ。
- finish.py の最後に出る「AAC にしたあと」の LUFS と dBTP を見て、そろったか確かめる（値は AGENTS.md）。
- 実写などを前後につなぐときは、部品を順に並べる（`映像=音`。音を書かない部品は、その動画の音を使う）。部品はどれも同じ大きさ・30fps にしておく。部品の音だけにフィルタをかける書き方（`映像=音#フィルタ`）は finish.py の頭にある。

```sh
uv run -q --with numpy python -I finish.py out/<名前>.mp4 out/intro.mp4=out/intro.wav out/render.mp4=audio/mix.wav
```

## 画面を確かめる

- 書き出しを最後まで待たずに、そのコマだけを撮って見る。撮り方は型の README のコマンド（例：`tools/render.py --still <秒>` で `out/still.png`）。
