import { useState } from 'react'
import Quantity from './Quantity.jsx'
import { FLAME, fmtT } from '../lib/format.js'
import { UNITS } from '../lib/units.js'

function frameUrlAt(frames, t) {
  if (!frames?.length || t == null) return null
  return frames.reduce((best, f) => (Math.abs(f.t - t) < Math.abs(best.t - t) ? f : best), frames[0]).url
}

export default function StepCard({ step, frames, onSeek, onSave, readOnly }) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [form, setForm] = useState(null)
  const openFlags = step.flags.filter((f) => !f.resolved)
  const img = frameUrlAt(frames, step.evidence_frame_t)

  function startEdit() {
    setForm({
      title: step.title,
      instruction: step.instruction,
      cue: step.cue || '',
      additions: step.additions.map((a) => ({
        ingredient: a.ingredient,
        amount_min: a.quantity.amount_min ?? '',
        amount_max: a.quantity.amount_max ?? '',
        unit: a.quantity.unit || 'tsp',
        display: '',
      })),
    })
    setEditing(true)
  }

  async function save(confirmOnly) {
    setBusy(true)
    setErr(null)
    try {
      const edit = confirmOnly
        ? { confirm: true }
        : {
            confirm: true,
            title: form.title,
            instruction: form.instruction,
            cue: form.cue,
            additions: form.additions.map((a, i) => {
              const orig = step.additions[i]
              const out = { index: i }
              if (a.ingredient !== orig.ingredient) out.ingredient = a.ingredient
              if (a.display.trim()) out.display = a.display.trim()
              if (a.amount_min !== '' && (Number(a.amount_min) !== orig.quantity.amount_min || Number(a.amount_max || a.amount_min) !== orig.quantity.amount_max || a.unit !== orig.quantity.unit)) {
                out.amount_min = Number(a.amount_min)
                out.amount_max = Number(a.amount_max || a.amount_min)
                out.unit = a.unit
              }
              return out
            }),
          }
      await onSave(step.index, edit)
      setEditing(false)
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className={`card overflow-hidden ${openFlags.length ? 'ring-2 ring-haldi' : ''}`}>
      <div className="grid gap-0 md:grid-cols-[220px_1fr]">
        <button className="relative block aspect-[3/4] bg-masala/5 md:aspect-auto md:h-full" onClick={() => onSeek?.(step.evidence_frame_t)} title="Video mein yeh pal dekho">
          {img && <img src={img} alt={`Step ${step.index + 1} frame`} className="h-full w-full object-cover" />}
          <span className="absolute bottom-2 left-2 rounded-md bg-masala/80 px-2 py-0.5 text-xs text-cream">{fmtT(step.evidence_frame_t)}</span>
        </button>
        <div className="p-5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-masala font-display text-lg text-cream">{step.index + 1}</span>
            <h3 className="text-xl font-bold">{step.title}</h3>
            {FLAME[step.flame] && <span className="chip bg-mirchi/10 text-mirchi">{FLAME[step.flame]}</span>}
            {step.whistles && <span className="chip bg-haldi/20 text-masala">{step.whistles} seeti</span>}
            {step.confirmed && <span className="chip bg-pudina/15 text-pudina">Confirmed</span>}
            {step.edited_by_user && <span className="chip bg-masala/10">Family ne badla</span>}
            <span className="ml-auto text-xs text-masala-soft">{fmtT(step.start_t)} – {fmtT(step.end_t)}</span>
          </div>

          {!editing ? (
            <>
              <p className="mt-3 text-lg leading-relaxed">{step.instruction}</p>
              {step.additions.length > 0 && (
                <ul className="mt-3 space-y-1.5">
                  {step.additions.map((a, i) => (
                    <li key={i} className="flex flex-wrap items-baseline gap-2">
                      <span className="text-masala-soft">{a.ingredient}:</span>
                      <Quantity q={a.quantity} onSeek={onSeek} />
                    </li>
                  ))}
                </ul>
              )}
              {step.cue && (
                <p className="mt-3 rounded-lg bg-pudina/10 px-3 py-2 text-sm"><b>Pehchaan:</b> {step.cue}</p>
              )}
              {step.duration_hint && <p className="mt-2 text-sm text-masala-soft">Time: “{step.duration_hint}”</p>}
            </>
          ) : (
            <div className="mt-3 space-y-3">
              <input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} maxLength={80} />
              <textarea className="input min-h-24" value={form.instruction} onChange={(e) => setForm({ ...form, instruction: e.target.value })} maxLength={600} />
              <input className="input" placeholder="Pehchaan: kaise pata chalega ki ho gaya?" value={form.cue} onChange={(e) => setForm({ ...form, cue: e.target.value })} maxLength={300} />
              {form.additions.map((a, i) => (
                <div key={i} className="grid grid-cols-2 gap-2 rounded-lg bg-masala/5 p-2 sm:grid-cols-[1.5fr_0.7fr_0.7fr_1fr]">
                  <input className="input" value={a.ingredient} onChange={(e) => { const ad = [...form.additions]; ad[i] = { ...a, ingredient: e.target.value }; setForm({ ...form, additions: ad }) }} />
                  <input className="input" type="number" min="0" step="0.25" placeholder="kam se kam" value={a.amount_min} onChange={(e) => { const ad = [...form.additions]; ad[i] = { ...a, amount_min: e.target.value }; setForm({ ...form, additions: ad }) }} />
                  <input className="input" type="number" min="0" step="0.25" placeholder="zyada se zyada" value={a.amount_max} onChange={(e) => { const ad = [...form.additions]; ad[i] = { ...a, amount_max: e.target.value }; setForm({ ...form, additions: ad }) }} />
                  <select className="input" value={a.unit} onChange={(e) => { const ad = [...form.additions]; ad[i] = { ...a, unit: e.target.value }; setForm({ ...form, additions: ad }) }}>
                    {UNITS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                  <input className="input col-span-2 sm:col-span-4" placeholder='Ya apne shabdon mein, jaise "ek chhoti katori"' value={a.display} onChange={(e) => { const ad = [...form.additions]; ad[i] = { ...a, display: e.target.value }; setForm({ ...form, additions: ad }) }} maxLength={120} />
                </div>
              ))}
            </div>
          )}

          {openFlags.length > 0 && !editing && (
            <div className="mt-4 rounded-xl bg-haldi/15 p-3">
              <div className="mb-2 font-display font-semibold text-haldi-dark">Dadi se confirm karo</div>
              <ul className="space-y-2">
                {openFlags.map((f, i) => {
                  const u = frameUrlAt(frames, f.frame_t)
                  return (
                    <li key={i} className="flex items-start gap-3 text-sm">
                      {u && (
                        <button onClick={() => onSeek?.(f.frame_t)} className="shrink-0">
                          <img src={u} alt="" className="h-14 w-10 rounded object-cover ring-1 ring-masala/20" />
                        </button>
                      )}
                      <span>{f.reason}</span>
                    </li>
                  )
                })}
              </ul>
            </div>
          )}

          {err && <div className="mt-3 text-sm text-mirchi">{err}</div>}
          {!readOnly && (
            <div className="mt-4 flex flex-wrap gap-2">
              {!editing ? (
                <>
                  {!step.confirmed && <button className="btn-haldi" disabled={busy} onClick={() => save(true)}>Sahi hai, confirm</button>}
                  <button className="btn-ghost" onClick={startEdit}>Badlo</button>
                </>
              ) : (
                <>
                  <button className="btn-primary" disabled={busy} onClick={() => save(false)}>Save + confirm</button>
                  <button className="btn-ghost" onClick={() => setEditing(false)}>Cancel</button>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </article>
  )
}
