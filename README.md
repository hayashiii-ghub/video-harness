# video-harness

コーディングエージェント（Claude Code など）に YouTube の動画を作らせるための「ハーネス」。決まり（AGENTS.md）・作業ごとの手順書（skill）・共通の道具（common/）・ほかのエージェントへの頼み方（herdr-templates/）だけを入れ、動画の型の中身（台本の決まり・立ち絵・背景）は入れていない。型は `formats/_template/` を写して作る。

## 要る物

| 物 | 使い道 |
|---|---|
| Mac（Apple Silicon） | 文字起こし（mlx-whisper）・鍵の読み出し（キーチェーン）・字（ヒラギノなど Mac 付属のフォント）が Mac 前提 |
| uv | Python の道具を依存ごと動かす（`uv run -q --with <ライブラリ> python -I <道具>`。各道具の頭に書いてある） |
| node | 声の道具（`common/tts.mjs`・`gen-batch.mjs`・`replicate-voice.mjs`） |
| ffmpeg（と fontconfig の `fc-match`） | 書き出し・音量の仕上げ |
| Gemini の API キー | 声（Gemini TTS）と手本の分析。環境変数 `GEMINI_API_KEY` で渡し、ファイルに書かない（キーチェーンから読むなら `GEMINI_API_KEY=$(security find-generic-password -s GEMINI_API_KEY -w)`） |
| Herdr（`herdr-core`）と、agy（Gemini）・codex・grok の CLI | 台本を別のモデルに見せる・画像を描かせる・最近の事実を調べる係を、対話のまま立てる |

Herdr のテンプレートは `herdr-templates/` にある。`~/.config/herdr-core/templates/` に写し、`<…>` の所（リポジトリと作業フォルダの絶対パス）を埋めて使う。

## 構造

| 置き場所 | 中身 |
|---|---|
| `AGENTS.md` | 全部の型に効く決まり（エージェント向け） |
| `.agents/skills/` | 作業の手順書7つ（start-video・write-script・voice・render・youtube・archive・new-format）。`.claude/skills` はここへのリンク |
| `common/` | 2つ以上の型で使う道具（声・声の後処理・音量の仕上げ・保管・立ち絵の切り分けと口の部品） |
| `formats/_template/` | 新しい型のひな形 |
| `herdr-templates/` | ほかのエージェント（Gemini・Grok・Codex）を立てるときのテンプレート |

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
2. 台本を書き、別のモデル（Gemini）に見せて直し、作り手に見せる（[`write-script`](.agents/skills/write-script/SKILL.md)）。
3. 声を作り、作り手が聞いて選ぶ（[`voice`](.agents/skills/voice/SKILL.md)）。
4. 書き出して音量をそろえる（[`render`](.agents/skills/render/SKILL.md)）。
5. YouTube に上げる（[`youtube`](.agents/skills/youtube/SKILL.md)）。
6. ZIP にして保管先へ。クラウドに上がって大きさが同じなら、手元の作業フォルダを片付ける（[`archive`](.agents/skills/archive/SKILL.md)）。

次の動画でも使う物は、片付ける前にリポジトリへ移す。
