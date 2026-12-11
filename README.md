# video-harness

コーディングエージェント（Claude Code など）に YouTube の動画を作らせるための「ハーネス」。決まり（AGENTS.md）・作業ごとの手順書（skill）・共通の道具（common/）だけを入れ、動画の型の中身（台本の決まり・立ち絵・背景）は入れていない。型は `formats/_template/` を写して作る。

## 要る物

| 物 | 使い道 |
|---|---|
| Mac（Apple Silicon） | 鍵の読み出し（キーチェーン）・字（ヒラギノなど Mac 付属のフォント）が Mac 前提 |
| uv | Python の道具を依存ごと動かす（`uv run -q --with <ライブラリ> python -I <道具>`。各道具の頭に書いてある） |
| node | 声の道具（`common/tts.mjs`・`gen-batch.mjs`・`replicate-voice.mjs`） |
| ffmpeg（と fontconfig の `fc-match`） | 書き出し・音量の仕上げ |
| CrispASR と Cohere Transcribe 2（gguf） | 声の聞き取り（字ごとの時刻。`common/asr.py`）。置き場所を環境変数 `ASR_ENGINE`・`ASR_MODEL` で渡す |
| Gemini の API キー | 声（Gemini TTS）と手本の分析。環境変数 `GEMINI_API_KEY` で渡し、ファイルに書かない（キーチェーンから読むなら `GEMINI_API_KEY=$(security find-generic-password -s GEMINI_API_KEY -w)`） |
| rex・jq と、agy（Gemini）・codex・grok の CLI | 台本を書かせる・声を聞いて選ばせる・絵を直す（agy の Gemini。文書では Neon）、絵をゼロから描かせる（codex）、最近の事実を調べる（grok）係を、rex のタブに対話のまま立てる（`common/ask.sh`）。エージェントも rex の端末で動かす |

## 構造

| 置き場所 | 中身 |
|---|---|
| `AGENTS.md` | 全部の型に効く決まり（エージェント向け） |
| `.agents/skills/` | 作業の手順書7つ（start-video・write-script・voice・render・youtube・archive・new-format）。`.claude/skills` はここへのリンク |
| `common/` | 2つ以上の型で使う道具（声・声の聞き取り・声の後処理・縦の Shorts の書き出しの共通の所・録画を塊に分ける・音量の仕上げ・保管・立ち絵の切り分けと口の部品・別の AI に頼む） |
| `formats/_template/` | 新しい型のひな形 |

型は `formats/<型>/` に置く。1つの型だけで使う道具と素材は、その型の `tools/`・`assets/` に置く。2つ以上の型で使う素材は `assets/` に置く。

## 型を足す

`formats/_template/` を `formats/<型>/` に写し、README.md と AGENTS.md の見出しを埋める。手本のチャンネルの調べ方と、立ち絵・曲の作り方は skill の [`new-format`](.agents/skills/new-format/SKILL.md)。

## 置き場所

| 置き場所 | 置く物 | いつまで |
|---|---|---|
| このリポジトリ | 手順書（README・AGENTS・skill）・型・共通の道具・何度も使う素材 | ずっと |
| 作業フォルダ（例：`~/work/sandbox/<日付>/<名前>`） | 作っている途中の動画1本ぶん | 完成して保管し、確かめるまで |
| 保管先（例：Google Drive の `videos/`・`archive/`） | `videos/YYYY-MM-DD-slug/` に戻す用の ZIP・`.sha256`・README・`archive.py`・`metadata.json`。`archive/` に型を作ったあとも使う手本の資料 | ずっと |

## 1本の流れ

1. 型を作業フォルダに写す（skill の [`start-video`](.agents/skills/start-video/SKILL.md)）。
2. 台本を Neon（agy の Gemini）に書かせ、決まりに合わせて直し、作り手に見せる（[`write-script`](.agents/skills/write-script/SKILL.md)）。
3. 声を作り、Neon が聞いて場面ごとに選び、最後に作り手が聞いて決める（[`voice`](.agents/skills/voice/SKILL.md)）。
4. 書き出して音量をそろえる（[`render`](.agents/skills/render/SKILL.md)）。
5. YouTube に上げる（[`youtube`](.agents/skills/youtube/SKILL.md)）。
6. ZIP にして保管先へ。クラウドに上がって大きさが同じなら、手元の作業フォルダを片付ける（[`archive`](.agents/skills/archive/SKILL.md)）。

次の動画でも使う物は、片付ける前にリポジトリへ移す。
