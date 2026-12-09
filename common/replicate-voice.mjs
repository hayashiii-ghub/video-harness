// 作り手の声を Gemini で複製し、声の ID（voice_…）を作る。複製した声には期限があるので、切れたら同じ録音でこれを実行し直す。
//   GEMINI_API_KEY=... node replicate-voice.mjs <見本の録音> <同意文の録音> [表示名]   … 作業フォルダで実行する（script.json と assets/voice/ を読み書きする）
// 見本は動画で出したい調子で10〜30秒。複製した声は見本の勢いや抑揚をまねる。同意文は決まった文を作り手が読む：
//   私はこの音声の所有者であり、Googleがこの音声を使用して音声合成モデルを作成することを承認します。
// 見本と同意文は同じマイク・同じ部屋・同じ距離と大きさで録る（違うと「話者が一致しない」で弾かれる）。
// モデルは script.json の model（環境変数 TTS_MODEL でもよい）。
// できた ID と期限（expire_time）は assets/voice/replicated-voice.json に書く。script の voice を空にしておくと、tts.mjs・gen-batch.mjs がここから読む。
// リポジトリの assets/voice/ にも写してコミットする（GitHub が非公開だから置いている。画面には ID を出さない）。
// 鍵は環境変数からだけ読む（ファイルに書かない）。
import { readFileSync, writeFileSync, rmSync, mkdirSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const [source, consent, name] = process.argv.slice(2)
const key = process.env.GEMINI_API_KEY
if (!key || !source || !consent) throw new Error('usage: GEMINI_API_KEY=... node replicate-voice.mjs <見本> <同意文> [表示名]')
const root = import.meta.dirname + '/'
const model = process.env.TTS_MODEL || JSON.parse(readFileSync(root + 'script.json', 'utf8')).model
if (!model) throw new Error('script.json に model（声のモデルの名前）を書く（環境変数 TTS_MODEL でもよい）')

// 前後の無音を落とし、24kHz・モノラル・16bit の WAV にする。見本の長さ（10〜30秒）はここで確かめる
// パイプに書くと WAV の長さ欄が 0xFFFFFFFF のままになり、400 で弾かれるので、いったんファイルに書く
function wav(path) {
  const tmp = join(tmpdir(), `replicate-${process.pid}.wav`)
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', path, '-af', 'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse',
    '-ar', '24000', '-ac', '1', '-c:a', 'pcm_s16le', '-map_metadata', '-1', '-bitexact', tmp])
  const out = readFileSync(tmp)
  rmSync(tmp)
  return { data: out.toString('base64'), seconds: (out.length - 44) / 48000 }
}
const src = wav(source)
const con = wav(consent)
console.log(`見本 ${src.seconds.toFixed(1)}秒、同意文 ${con.seconds.toFixed(1)}秒`)
if (src.seconds < 10 || src.seconds > 30) throw new Error('見本は10〜30秒にしてください')

const res = await fetch('https://generativelanguage.googleapis.com/v1beta/voices', {
  method: 'POST',
  headers: { 'x-goog-api-key': key, 'Content-Type': 'application/json' },
  body: JSON.stringify({
    store: true,
    voice: {
      model,
      type: 'replicated',
      // 通ったことのある表示名は英小文字・数字・ハイフンだけの物なので、既定もそうする
      display_name: name ?? `voice-${new Date().toISOString().slice(0, 10)}`,
      replicated: {
        source_audio: { mime_type: 'audio/wav', data: src.data },
        consent_audio: { mime_type: 'audio/wav', data: con.data },
      },
    },
  }),
})
const data = await res.json()
if (!res.ok || !data.id) throw new Error(`${res.status} ${JSON.stringify(data.error ?? data).slice(0, 1500)}`)
const out = root + 'assets/voice/replicated-voice.json'
mkdirSync(root + 'assets/voice', { recursive: true })
writeFileSync(out, JSON.stringify({ ...data, created: new Date().toISOString(), source, consent }, null, 2))
console.log('声の ID を', out, 'に書いた。期限:', data.expire_time)
