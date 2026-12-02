// 声（audio/<id>.wav）の無い場面を、同じ章の中で続くまとまりごとに1回の問い合わせで読ませ、audio/batch/<最初>__<最後>.wav に保存する。
// 切り分けは split-batch.py。声のモデルは1日の回数に上限がある（Tier 1 で100回）ので、場面ごとに頼むと長尺では足りない。
//   GEMINI_API_KEY=... node gen-batch.mjs           … 声の無い全場面
//   GEMINI_API_KEY=... node gen-batch.mjs c07 c08   … 場面 ID がこの文字で始まる場面だけ
// モデルは TTS_MODEL → script.json の model。声は TTS_VOICE → script.json の voice → assets/voice/replicated-voice.json の id。鍵は環境変数からだけ読む。
// 話し方は TTS_STYLE → script.json の style（短い英語の指示。文とは別の欄で渡すので読み上げられない。無いと冒頭が片言に聞こえた型があった）。
// 作り直すときは audio/<id>.wav を消す（audio/batch に同じ名前の wav があると読ませないので、あればそれも消す）。
// まとめ読みで起きたこと：最後の場面のあとに約50秒の小さな雑音と「プツッ」が付く、最後の場面を2回続けて読む、文の頭の「……」を「ええ」と読む。
// 切り分けたら check-audio.py で探し、外れた場面は1場面だけで読ませ直す。
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'node:fs'

const root = import.meta.dirname + '/'
const s = JSON.parse(readFileSync(root + 'script.json', 'utf8'))
const key = process.env.GEMINI_API_KEY
const model = process.env.TTS_MODEL || s.model
const voiceFile = root + 'assets/voice/replicated-voice.json'
const voice = process.env.TTS_VOICE || s.voice || (existsSync(voiceFile) ? JSON.parse(readFileSync(voiceFile, 'utf8')).id : '')
if (!key) throw new Error('GEMINI_API_KEY is not set')
if (!model) throw new Error('script.json に model を書く（環境変数 TTS_MODEL でもよい）')
if (!voice) throw new Error('声の複製の ID を assets/voice/replicated-voice.json に置く（replicate-voice.mjs が書く。環境変数 TTS_VOICE でもよい）')
const style = process.env.TTS_STYLE || s.style
const only = process.argv.slice(2)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const runs = []
s.scenes.forEach((x, i) => {
  if (!x.tts || existsSync(`${root}audio/${x.id}.wav`) || (only.length && !only.some((p) => x.id.startsWith(p)))) return
  const prev = runs.at(-1)?.at(-1)
  if (prev && prev === s.scenes[i - 1] && prev.chapter === x.chapter) runs.at(-1).push(x)
  else runs.push([x])
})
mkdirSync(root + 'audio/batch', { recursive: true })
for (const run of runs) {
  const out = `audio/batch/${run[0].id}__${run.at(-1).id}.wav`
  if (existsSync(root + out)) continue
  // 場面の切れ目を長い間にするため、段落で区切る
  const text = run.map((x) => x.tts).join('\n\n')
  for (let a = 0; ; a++) {
    const res = await fetch('https://generativelanguage.googleapis.com/v1beta/interactions', {
      method: 'POST', headers: { 'x-goog-api-key': key, 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, input: [{ type: 'user_input', content: [{ type: 'text', text, ...(style ? { annotations: [{ type: 'speech_metadata', style }] } : {}) }] }],
        response_format: { type: 'audio', mime_type: 'audio/wav', sample_rate: 24000 }, generation_config: { speech_config: [{ voice }] }, stream: false }),
      signal: AbortSignal.timeout(600000),
    }).catch((e) => ({ status: 599, json: async () => ({ error: String(e) }) }))
    const data = await res.json().catch(() => ({}))
    const audio = data.steps?.flatMap((t) => t.content ?? []).find((c) => c.type === 'audio' && c.data)
    if (audio) { writeFileSync(root + out, Buffer.from(audio.data, 'base64')); console.log(out, run.length, '場面', text.length, '字'); break }
    if ((res.status === 429 || res.status >= 500) && a < 4) { console.log(out, res.status, 'wait', JSON.stringify(data.error ?? '').slice(0, 160)); await sleep(30000 * (a + 1)); continue }
    console.log(out, 'FAIL', res.status, JSON.stringify(data.error ?? data).slice(0, 300)); break
  }
}
