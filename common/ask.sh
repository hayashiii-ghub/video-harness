#!/usr/bin/env bash
# 別の AI に頼む。rex のタブで対話のまま立てて、係の決まりと頼みを送り、手が止まるまで待つ。
#   common/ask.sh new <係> <名前> "<頼む文>"   係は gemini（台本を見る）・gemini-image（今ある絵を直す）・grok（調べる）・codex（絵と素材をゼロから作る）。1行目に block の ID を出す
#   common/ask.sh send <block> "<頼む文>"      同じ相手に続けて頼む
#   common/ask.sh answer <block> [json]         agy（gemini の係）の最後の答えを、会話の記録から字のまま出す。json を付けると、最初の json のコードブロックの中だけ
# 終わると最後の状態（done・idle・blocked・error）を出す。答えは rex capture -b <block> --unwrap --trim で読む（画面は折り返しと飾りが入るので、字のまま要る物は answer）。
set -euo pipefail
# rex の外から動かすと、作り手が見ていないセッションにタブが開く
[[ -n ${REX_BLOCK:-} ]] || { echo "rex の中の端末で動かす（REX_BLOCK が無い）" >&2; exit 1; }
repo=$(cd "$(dirname "$0")/.." && pwd)
# 作業フォルダに写した物から動かすと、相手がリポジトリの AGENTS.md と skill を読めない
[[ -d $repo/.agents/skills ]] || { echo "リポジトリの common/ask.sh を動かす（ここは ${repo}）" >&2; exit 1; }

# 相手が rex に知らせている状態と、その時刻
status() { rex block call -b "$1" program_status | jq -r '[.records[] | select(.id == null)][0] | "\(.state) \(.updated_at)"'; }

send() {
  local b=$1 before now i
  for ((i = 0; i < 60; i++)); do
    before=$(status "$b")
    [[ $before =~ ^(idle|done|error)\  ]] && break
    sleep 1
  done
  [[ $before =~ ^(idle|done|error)\  ]] || { echo "頼める状態でない（${before}）" >&2; exit 1; }
  # 立てた直後は idle と出ても入力欄がまだ受けず、頼みが消える（agy）
  sleep 3
  # rex send だと、頼む文の改行が1行ごとの送信になる
  rex api call -s "$b" block.event "$(jq -n --arg b "$b" --arg t "$2" '{block_id: $b, event: {type: "paste", payload: {text: $t}}}')" >/dev/null
  sleep 1
  rex send-key -b "$b" enter
  # 前の回の done を今回の終わりと取り違えないよう、状態の時刻が変わってから終わりを見る
  for ((i = 0; i < 1800; i++)); do
    now=$(status "$b")
    if [[ $now != "$before" && $now != working\ * ]]; then echo "${now%% *}"; return; fi
    if [[ $now == "$before" && $i -ge 30 ]]; then echo "頼みが届いていない（${now}）" >&2; exit 1; fi
    sleep 1
  done
  echo "時間切れ（${now}）" >&2
  exit 1
}

case ${1:-} in
new)
  case ${2:-} in
  gemini)
    cmd=(/opt/homebrew/bin/agy --model gemini-pro-orchestrator-neon --mode auto --add-dir "$HOME/work/sandbox" --settings "{\"permissions\":{\"allow\":[\"read_file($repo)\",\"read_file($HOME/work/sandbox)\"]}}")
    role='あなたは動画の台本と声を確かめる係。始める前に、このリポジトリの AGENTS.md、`.agents/skills/write-script/SKILL.md`、頼みにある型の `formats/<型>/AGENTS.md` を読み、その決まりに従う（要約で済ませず、決まりの文を守る）。

- ファイルは書かない・直さない。答えはこの画面に書く。直す案は「前：」「後：」で、前は台本の文字そのまま。
- 台本や材料のファイルは、頼みに書かれた道筋（多くは ~/work/sandbox/ の中）から読む。
- 作り手が言っていない体験・数字・事実を足さない。確かめたことと推測を分ける。
- 終わったら、最後に「— 以上 —」とだけ書いた行を置く。'
    ;;
  gemini-image)
    cmd=(/opt/homebrew/bin/agy --model gemini-pro-orchestrator-neon --mode auto --add-dir "$HOME/work/sandbox" --settings "{\"permissions\":{\"allow\":[\"read_file($repo)\",\"read_file($HOME/work/sandbox)\",\"write_file($HOME/work/sandbox)\"]}}")
    role='あなたは今ある絵を直す係。始める前に、このリポジトリの AGENTS.md と、頼みに関係する `.agents/skills/<名前>/SKILL.md` と `formats/<型>/AGENTS.md` を読み、その決まりに従う。

- 書くのは、頼みで言われた sandbox の中のフォルダだけ。リポジトリのファイルは直さない。
- 変えてよいと言われた所の外は、元と画素で同じに保つ。終わったら元と画素で比べ、変わった範囲を書く。
- 終わったら、作ったファイルの道筋と確かめたことを書き、最後に「— 以上 —」とだけ書いた行を置く。'
    ;;
  grok)
    cmd=(/opt/homebrew/bin/grok --permission-mode auto)
    role='あなたは調べる係。始める前に、このリポジトリの AGENTS.md と、頼みに関係する `.agents/skills/<名前>/SKILL.md`（曲・X なら new-format）を読み、その決まりに従う。

- 調べた事実には出典（URL・日付）を付け、確かめたことと推測を分けて書く。
- ファイルは、頼みで書く場所を言われたときだけ、その場所にだけ書く。リポジトリのファイルは直さない。
- 答えはこの画面に書く。終わったら、最後に「— 以上 —」とだけ書いた行を置く。'
    ;;
  codex)
    cmd=(/opt/homebrew/bin/codex -m gpt-6.2-sol --add-dir "$HOME/work/sandbox" --approve-for-me)
    role='あなたは絵と素材をゼロから作る係。始める前に、このリポジトリの AGENTS.md と、頼みに関係する `.agents/skills/<名前>/SKILL.md` と `formats/<型>/AGENTS.md` を読み、その決まりに従う。

- 書くのは、頼みで言われた sandbox の中のフォルダだけ。リポジトリのファイルは、頼みで言われない限り直さない。
- 元の絵を直すときは、変えてよい所の外が画素で同じか確かめて、変わった範囲を書く。
- 終わったら、作ったファイルの道筋と確かめたことを書き、最後に「— 以上 —」とだけ書いた行を置く。'
    ;;
  *) echo "係は gemini・gemini-image・grok・codex" >&2; exit 1 ;;
  esac
  made=$(rex run -c "$repo" --focus=false --json -- "${cmd[@]}")
  b=$(jq -r '.block_ids[0]' <<<"$made")
  rex window rename "$(jq -r '.window_id' <<<"$made")" "$3" >/dev/null
  echo "$b"
  send "$b" "$role"$'\n\n'"$4"
  ;;
send) send "$2" "$3" ;;
answer)
  # 窓の中の agy が開いている会話（brain/<ID>）を探す。いちばん新しい記録を読むと、別のセッションの agy の答えを拾う
  pid=$(rex block call -b "$2" process | jq -r .child.pid)
  id=$(lsof -Fn -p "$pid" | grep -o 'brain/[0-9a-f-]\{36\}' | head -1)
  [[ -n $id ]] || { echo "agy の会話が見つからない（${2}）" >&2; exit 1; }
  a=$(jq -rs '[.[] | select(.type == "PLANNER_RESPONSE")][-1].content' "$HOME/.gemini/antigravity-cli/$id/.system_generated/logs/transcript_full.jsonl")
  if [[ ${3:-} == json ]]; then awk '/^```json/{f=1; next} /^```/{if (f) exit} f' <<<"$a"; else echo "$a"; fi
  ;;
*) sed -n '2,6p' "$0" >&2; exit 1 ;;
esac
