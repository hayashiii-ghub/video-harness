// script.json の読み上げ文（tts）を Gemini TTS で読ませ、場面ごとの WAV にする。
//   GEMINI_API_KEY=... node tts.mjs                           … script.json の voice・model で audio/<場面id>.wav（全場面を読み直して上書きする）
//   GEMINI_API_KEY=... node tts.mjs s2 s3                     … 指定した場面だけ（声のモデルは1日の回数に上限があり、Tier 1 で100回）
//   GEMINI_API_KEY=... node tts.mjs --voices Charon,Orus      … 声の聞き比べ。audio/voices/<声>/<場面id>.wav と、つないだ audio/voices/<声>.wav
//   GEMINI_API_KEY=... node tts.mjs --voice voice_… --style "…" … 作り手の声の複製で読ませる（style は話し方の短い指示。英語が勧められている）
// モデルは --model → TTS_MODEL → script.json の model。声は --voice → TTS_VOICE → script.json の voice → assets/voice/replicated-voice.json の id。
// モデルの名前は時期で変わり、声の複製の ID は作り手の物なので、どちらもここには書かない（ID は assets/voice/ に置く）。
// 鍵は環境変数からだけ読む（ファイルに書かない）。指示文を前に付けると読み上げてしまうので、文だけを渡す。
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs'
import { execFileSync } from 'node:child_process'

const dir = import.meta.dirname + '/'
const args = process.argv.slice(2)
const opt = (name, fallback) => (args.includes(name) ? args.splice(args.indexOf(name), 2)[1] : fallback)
const script = JSON.parse(readFileSync(dir + 'script.json', 'utf8'))
const model = opt('--model', process.env.TTS_MODEL || script.model)
const voices = opt('--voices', null)?.split(',').map((v) => v.trim()).filter(Boolean)
// Shorts の型の tools/whole.py は whole/ に写して動かすので、一つ上の assets/ も見る
const voiceFile = [dir, dir + '../'].map((d) => d + 'assets/voice/replicated-voice.json').find(existsSync)
const voice = opt('--voice', process.env.TTS_VOICE || script.voice) || (voiceFile ? JSON.parse(readFileSync(voiceFile, 'utf8')).id : '')
const style = opt('--style', script.style)
const unknown = args.filter((id) => !script.scenes.some((s) => s.id === id))
if (unknown.length) throw new Error(`script.json に無い場面：${unknown.join(' ')}`)
const scenes = args.length ? script.scenes.filter((s) => args.includes(s.id)) : script.scenes
const key = process.env.GEMINI_API_KEY
if (!key) throw new Error('GEMINI_API_KEY is not set')
if (!model) throw new Error('script.json に model（声のモデルの名前）を書く（環境変数 TTS_MODEL でもよい）')
if (!voices && !voice) throw new Error('script.json に voice（声の名前）を書くか、声の複製の ID を assets/voice/replicated-voice.json に置く（replicate-voice.mjs が書く。環境変数 TTS_VOICE でもよい）')

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
// 作り手の声を複製した声（voice_… / voicekey_…）は generateContent では呼べず、Interactions API で呼ぶ。
// 話し方（script.json の style、場面の style）は文とは別の欄で渡すので、読み上げられない。
async function speakReplicated(text, voice, style) {
  for (let attempt = 0; attempt < 6; attempt++) {
    const part = { type: 'text', text, ...(style ? { annotations: [{ type: 'speech_metadata', style }] } : {}) }
    const res = await fetch('https://generativelanguage.googleapis.com/v1beta/interactions', {
      method: 'POST',
      headers: { 'x-goog-api-key': key, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model,
        input: [{ type: 'user_input', content: [part] }],
        response_format: { type: 'audio', mime_type: 'audio/wav', sample_rate: 24000 },
        generation_config: { speech_config: [{ voice }] },
        stream: false,
      }),
    })
    const data = await res.json()
    if (res.status === 429 || res.status >= 500) {
      const wait = 15000 * (attempt + 1)
      console.log(`  ${res.status}, ${wait / 1000}秒待って再試行`)
      await sleep(wait)
      continue
    }
    const audio = data.steps?.flatMap((s) => s.content ?? []).find((c) => c.type === 'audio' && c.data)
    if (!res.ok || !audio) throw new Error(`${res.status} ${JSON.stringify(data.error ?? data).slice(0, 300)}`)
    return Buffer.from(audio.data, 'base64')
  }
  throw new Error('rate limited')
}

async function speak(text, voice, style) {
  if (/^voice(key)?_/.test(voice)) return speakReplicated(text, voice, style)
  for (let attempt = 0; attempt < 6; attempt++) {
    const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
      method: 'POST',
      headers: { 'x-goog-api-key': key, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        contents: [{ parts: [{ text }] }],
        generationConfig: { responseModalities: ['AUDIO'], speechConfig: { voiceConfig: { prebuiltVoiceConfig: { voiceName: voice } } } },
      }),
    })
    const data = await res.json()
    if (res.status === 429 || res.status >= 500) {
      const wait = 15000 * (attempt + 1)
      console.log(`  ${res.status}, ${wait / 1000}秒待って再試行`)
      await sleep(wait)
      continue
    }
    const part = data.candidates?.[0]?.content?.parts?.find((p) => p.inlineData)?.inlineData
    if (!res.ok || !part) throw new Error(`${res.status} ${JSON.stringify(data.error ?? data).slice(0, 300)}`)
    // L16（生の PCM）で返ることがあるので、WAV に包む
    const pcm = Buffer.from(part.data, 'base64')
    if (part.mimeType.includes('wav')) return pcm
    const rate = Number(/rate=(\d+)/.exec(part.mimeType)?.[1] ?? 24000)
    const head = Buffer.alloc(44)
    head.write('RIFF', 0); head.writeUInt32LE(36 + pcm.length, 4); head.write('WAVE', 8); head.write('fmt ', 12)
    head.writeUInt32LE(16, 16); head.writeUInt16LE(1, 20); head.writeUInt16LE(1, 22); head.writeUInt32LE(rate, 24)
    head.writeUInt32LE(rate * 2, 28); head.writeUInt16LE(2, 32); head.writeUInt16LE(16, 34); head.write('data', 36); head.writeUInt32LE(pcm.length, 40)
    return Buffer.concat([head, pcm])
  }
  throw new Error('rate limited')
}

if (voices) {
  for (const voice of voices) {
    const out = `${dir}audio/voices/${voice}/`
    mkdirSync(out, { recursive: true })
    for (const s of scenes) {
      if (existsSync(`${out}${s.id}.wav`)) continue
      writeFileSync(`${out}${s.id}.wav`, await speak(s.tts, voice))
      console.log(`${voice} ${s.id}`)
    }
    // 聞き比べ用に、場面のあいだを 0.5 秒あけてつなぐ
    const list = scenes.map((s) => `file '${out}${s.id}.wav'\nfile '${dir}audio/voices/gap.wav'`).join('\n')
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '0.5', '-c:a', 'pcm_s16le', `${dir}audio/voices/gap.wav`])
    writeFileSync(`${dir}audio/voices/list.txt`, list)
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', `${dir}audio/voices/list.txt`, '-ar', '24000', '-ac', '1', '-c:a', 'pcm_s16le', `${dir}audio/voices/${voice}.wav`])
    console.log(`→ audio/voices/${voice}.wav`)
  }
} else {
  for (const s of scenes) {
    writeFileSync(`${dir}audio/${s.id}.wav`, await speak(s.tts, voice, s.style ?? style))
    console.log(`${s.id} ${/^voice(key)?_/.test(voice) ? '作り手の声の複製' : voice}`)
  }
}
