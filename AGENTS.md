# AGENTS.md

作り方の案内は [README.md](README.md)。型だけの決まりは `formats/<型>/AGENTS.md`（作り方は同じ所の README.md）。文書はこの README・AGENTS の組と、ある作業の時だけ読む手順の skill（`.agents/skills/<名前>/SKILL.md`。`.claude/skills` はそこへのリンク）にする。文書には決まりと手順だけを書き、経緯（だれがいつ言ったか）と、結果に要らないやり取りの過程は書かない。エージェントは、rex の端末で、このリポジトリで起動する（作業フォルダで起動すると、このリポジトリの AGENTS.md と skill は読まれない。rex の外で起動すると、別の AI に頼む `common/ask.sh` が動かない）。

「作り手」は、このリポジトリで動画を作る人（エージェントに頼む人）を指す。

| 作業 | skill |
|---|---|
| 新しい動画の作業フォルダを作る・型を写して始める | [`start-video`](.agents/skills/start-video/SKILL.md) |
| 台本・タイトル・サムネの文を書く | [`write-script`](.agents/skills/write-script/SKILL.md) |
| 声を作る・選ぶ・読み直す・声の雑音を直す・声の複製を作り直す | [`voice`](.agents/skills/voice/SKILL.md) |
| 書き出す・速さを変える・仕上げ（音量）・画面を確かめる | [`render`](.agents/skills/render/SKILL.md) |
| YouTube に上げる・設定する・投稿の係に投稿を頼む | [`youtube`](.agents/skills/youtube/SKILL.md) |
| 完成した動画を保管する・保管した ZIP から戻す・手元を片付ける | [`archive`](.agents/skills/archive/SKILL.md) |
| 新しい型を足す・手本のチャンネルを調べる・曲やジングルを作る・X や最近の事実を調べる | [`new-format`](.agents/skills/new-format/SKILL.md) |

## 動画をつくるとき

- 動画ごとの作業は、リポジトリの外の作業フォルダ（例：`~/work/sandbox/<日付>/<名前>`）で行う（始め方は skill の `start-video`）。このリポジトリには、手順書・型・共通の道具・何度も使う素材だけを置く。置き場所の分け方は README の表。
- 決まりと道具は、効く範囲の階層に置く。全部の型に効く決まりはこの AGENTS.md、作業の手順は skill（型ごとの値は書かず、型の AGENTS.md を指す）、型だけの決まりと値は `formats/<型>/AGENTS.md`、型の中のシリーズだけの決まりは `formats/<型>/<シリーズ>/AGENTS.md`。道具は、2つ以上の型で使う物を `common/`、1つの型だけで使う物を `formats/<型>/tools/` に置く。`common/` を直したら、どの型でも最後まで通るか確かめる。型を足す手順は skill の `new-format`（ひな形は `formats/_template/`）。
- 完成した動画・声の音声・実写の画面収録とスクショ（`in/`）・node_modules はリポジトリに入れない。声の複製の ID（`assets/voice/replicated-voice.json`）を置くのは、リポジトリが非公開のときだけ。公開・共有するときは消す（skill の `voice`）。script.json やログには ID を書かない。声を作り直すときの録音は Git に入れない。
- 作業先でも `common/.gitignore` の除外を保ち、`git add -f` で回避しない。除外は原本の削除を意味しない。
- 台本は、どの型でも、最初から Neon（agy の Gemini）に書かせる。手順は skill の `write-script`。
- 音を聞いて決めること（どの声を使うか・読み直す場面・録画のどこを捨てるか・字幕の文）は Neon がし、場面の id か塊の番号で答えさせる（JSON）。切る所と時刻は機械が決め、Neon の答えの秒は使わない。聞き取りは Cohere（`common/asr.py`）で、字の時刻にだけ使う。エージェントは道具を動かし、Neon の答えをファイルに置く。最後は作り手が聞いて決める。手順は skill の `voice`（声）と型の README（録画）。
- 効果音はやわらかく、数を絞る。
- BGM と効果音はコードで作る（型の AGENTS.md で素材を決めた型は、その決まりを取る）。AI で作った音や外の素材を使うときは、その音のライセンスを作り手に伝えてから（手順は skill の `new-format`）。
- 最近の事実（株価・上場・新しいモデルなど）の調べものと、X（旧 Twitter）を調べることは、Grok Build に聞く（`common/ask.sh` の係 `grok`。立て方は skill の `write-script` の「台本を Neon に書かせる」と同じ。X の手順は skill の `new-format`）。リアルタイムに近い情報が要らない調べものは Neon に聞く。
- Suno で BGM を作るときは、Suno への指示文を Neon に書かせ、使う曲は作り手が聞いて選ぶ（手順は skill の `new-format`）。
- 新しい素材を `assets/` に足すときは、ライセンスの文も一緒に置く。
- 公開範囲は作り手が決める。
- 手本の人をまねる型でも、手本の人の名前は題・説明・ハッシュタグに出さない。立ち絵は作り手の絵にし、手本の人に似せない（型で作り手が決めて手本から写した物は、型の決まりを取る）。手本の言い回し・たとえ・あだ名・経歴の言葉は写さず、作り手の物にする（型で言葉ごと写すと決めた決まり文句は除く）。

## 進め方

- 作った物の明らかな不具合（誤字・はみ出し・映ってはいけない物など）は、直してから伝える。中身の判断が要る物（言い回しの好み・何を載せるか・長さ）は聞く。
- ニュースの解説では、その会社のロゴ・アイコンを使ってよい。
- 作り手に見せるファイル（動画・音声・台本・絵）は、作り手が見ている所に送る。Claude Code の Remote Control（SendUserFile）が受け取れるのはセッションのフォルダ（このリポジトリ）の中のファイルだけなので、sandbox の物は Git の対象外の `.cache/send/<日付>-<名前>/` に写してから送る。1ファイル 30 MiB までなので、長尺は見る用に軽くした版を送る。
- 裏でやる別の作業は、rex の新しいタブで Claude Code を立てて任せる（`rex run -c <リポジトリ> --focus=false -- claude "<頼み>"`、名前は `rex window rename`）。

## 完成後の保管

- 保管済みになる前は、原本を動かさない・消さない。保管と片付けは毎回作り手から指示を待たず、skill の `archive` の手順で作業の終了工程として行う。検証済みの作業データをゴミ箱へ移すための個別確認は不要。

## 声

- Gemini TTS（ほかの声を使う型は、型の AGENTS.md）。鍵は環境変数からだけ読み、ファイルに書かない。手順は skill の `voice`。
- 声は作り手が聞き比べて選ぶ。

## 書き出し

- Shorts は 1.1倍速で書き出す（型の AGENTS.md に速さを書いた型は、その速さ）。長尺の速さは型の AGENTS.md（書いていない型は等倍）。
- 仕上げは `common/finish.py` で、どの型も -11 LUFS・トゥルーピーク -1 dBTP 以下にそろえる。手順は skill の `render`。
