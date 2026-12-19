import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import Quantity from '../components/Quantity.jsx'
import { api } from '../lib/api.js'
import { FLAME } from '../lib/format.js'

// Cook Mode: one step per screen, big text, Polly reads the step aloud.
export default function CookPage({ shared }) {
  const { id, token } = useParams()
  const [item, setItem] = useState(null)
  const [i, setI] = useState(0)
  const [error, setError] = useState(null)
  const [speaking, setSpeaking] = useState(false)
  const [seeti, setSeeti] = useState(0)
  const audio = useRef(null)

  useEffect(() => {
    ;(shared ? api.getShared(token) : api.getRecipe(id)).then(setItem).catch((e) => setError(e.message))
  }, [id, token, shared])

  useEffect(() => {
    const onKey = (e) => {
      if (!item?.recipe) return
      if (e.key === 'ArrowRight') setI((v) => Math.min(item.recipe.steps.length - 1, v + 1))
      if (e.key === 'ArrowLeft') setI((v) => Math.max(0, v - 1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [item])

  useEffect(() => {
    audio.current?.pause()
    setSpeaking(false)
    setSeeti(0)
  }, [i])

  async function speak() {
    try {
      setSpeaking(true)
      const { audioUrl } = shared ? await api.speakShared(token, i) : await api.speak(id, i)
      audio.current.src = audioUrl
      await audio.current.play()
    } catch (e) {
      setError(e.message)
      setSpeaking(false)
    }
  }

  if (error && !item) return <main className="p-6 text-mirchi">{error}</main>
  if (!item?.recipe) return <main className="p-6 text-masala-soft">Load ho raha hai...</main>
  const steps = item.recipe.steps
  const step = steps[i]
  const frame = item.frames?.length
    ? item.frames.reduce((b, f) => (Math.abs(f.t - step.evidence_frame_t) < Math.abs(b.t - step.evidence_frame_t) ? f : b), item.frames[0])
    : null
  const back = shared ? `/s/${token}` : `/r/${id}`

  return (
    <main className="flex min-h-screen flex-col bg-masala text-cream">
      <div className="flex items-center justify-between px-4 py-3">
        <Link to={back} className="text-sm underline">← Recipe</Link>
        <div className="font-display text-lg">{item.recipe.title}</div>
        <div className="text-sm">{i + 1} / {steps.length}</div>
      </div>
      <div className="h-1.5 bg-cream/10"><div className="h-full bg-haldi transition-all" style={{ width: `${((i + 1) / steps.length) * 100}%` }} /></div>
      <div className="mx-auto grid w-full max-w-5xl flex-1 items-center gap-6 px-4 py-6 md:grid-cols-[minmax(0,320px)_1fr]">
        {frame && <img src={frame.url} alt="" className="mx-auto max-h-[55vh] rounded-2xl object-cover shadow-lg" />}
        <div>
          <div className="font-display text-haldi">Step {i + 1}{FLAME[step.flame] ? ` · ${FLAME[step.flame]}` : ''}</div>
          <h1 className="mt-1 text-4xl font-bold md:text-5xl">{step.title}</h1>
          <p className="mt-4 text-2xl leading-relaxed md:text-3xl">{step.instruction}</p>
          {step.additions.length > 0 && (
            <ul className="mt-5 space-y-2 text-xl">
              {step.additions.map((a, k) => (
                <li key={k} className="rounded-xl bg-cream/10 px-4 py-2">
                  {a.ingredient}: <Quantity q={a.quantity} compact />
                </li>
              ))}
            </ul>
          )}
          {step.cue && <p className="mt-5 rounded-xl bg-pudina/30 px-4 py-3 text-xl"><b>Pehchaan:</b> {step.cue}</p>}
          {step.whistles && (
            <div className="mt-5 flex items-center gap-4 rounded-xl bg-haldi/20 px-4 py-3 text-xl">
              <span><b>Seeti gino:</b> {seeti} / {step.whistles}</span>
              <button className="btn bg-haldi px-5 py-2 text-masala" onClick={() => setSeeti((v) => v + 1)}>+1 seeti</button>
              {seeti >= step.whistles && <span className="font-bold">Gas band karo!</span>}
            </div>
          )}
        </div>
      </div>
      {error && <div className="px-4 text-center text-sm text-haldi">{error}</div>}
      <div className="sticky bottom-0 flex items-center justify-between gap-3 bg-masala px-4 py-4">
        <button className="btn bg-cream/10 px-6 py-4 text-xl text-cream" disabled={i === 0} onClick={() => setI(i - 1)}>Pichla</button>
        <button className="btn bg-haldi px-6 py-4 text-xl text-masala" onClick={speak} disabled={speaking}>{speaking ? 'Bol rahi hai...' : 'Suno'}</button>
        <button className="btn bg-cream px-6 py-4 text-xl text-masala" disabled={i === steps.length - 1} onClick={() => setI(i + 1)}>Agla</button>
      </div>
      <audio ref={audio} onEnded={() => setSpeaking(false)} onPause={() => setSpeaking(false)} />
    </main>
  )
}
