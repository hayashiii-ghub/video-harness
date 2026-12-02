---
name: start-video
description: 新しい動画の作業フォルダを作るとき・型を写して始めるときに読む。sandbox への写し方、作業先の .gitignore、HyperFrames の型だけで要る npm install。
---

# 新しい動画を始める

動画1本ぶんの作業は `~/work/sandbox/<日付>/<名前>` で行う。このリポジトリから型（`formats/<型>/`）と `common/`・`assets/` を写して始める。

置き場所の分け方と要る道具は [README](../../../README.md)。

## 手順

1. 型を選ぶ。型の名前は `formats/` の下のフォルダ名（`_template` はひな形なので写さない）。作りかけの型は道具や素材がそろっていないことがあるので、どこまであるかは型の README で確かめる。
2. 写す。`D` には、まだ無いフォルダを指定する（あると、中の同じ名前のファイルが上書きされる）。

   ```sh
   cd <このリポジトリ>
   F=<型>   # 型の名前（formats/ の下のフォルダ名）
   D=~/work/sandbox/$(date +%F)/<名前>
   mkdir -p $D/audio && cp -R common/. assets formats/$F/. $D/ && cd $D
   ```

   型に `package.json` がある型（HyperFrames を使う型）だけ、続けて `npm install` を流す。

3. `common/.gitignore` も写るので、作業先でも動画・音声・モデル・依存キャッシュ・声の複製の ID は Git の対象外になる。その回の原本・採用素材・台本・編集コード・設定は、完成後に保管先へ保管する（skill の `archive`）。
4. 続きは、写した先の型の README（`$D/README.md`）の手順で進める。型だけの決まりは `$D/AGENTS.md`。見本を書き換えて始める型は、何を書き換えるかが型の README にある。
5. Gemini を使う道具の鍵の渡し方は skill の `voice`（鍵はファイルに書かない）。
