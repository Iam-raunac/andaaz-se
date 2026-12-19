import { useEffect, useState } from 'react'
import { api } from '../lib/api.js'
import { fmtT } from '../lib/format.js'

// "How was this made?" - shows the evidence behind the recipe: what Transcribe heard,
// what Nova saw, and every tool call the Strands Agent made.
export default function TracePanel({ recipeId, recipe, onSeek }) {
  const [data, setData] = useState(null)
  const [tab, setTab] = useState('agent')
  const [err, setErr] = useState(null)

  useEffect(() => {
    api.getTrace(recipeId).then(setData).catch((e) => setErr(e.message))
  }, [recipeId])

  const stats = recipe?.stats || {}
  const info = recipe?.model_info || {}
  return (
    <section className="card p-5">
      <h2 className="text-xl font-bold">How was this made? (the evidence)</h2>
      <div className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        <Stat label="Transcript lines" value={stats.transcript_segments} />
        <Stat label="Frames seen" value={stats.frames} />
        <Stat label="Quotes checked / rejected" value={`${stats.quotes_checked ?? 0} / ${stats.quotes_rejected ?? 0}`} />
        <Stat label="Agent tool calls" value={info.tool_calls} />
      </div>
      <p className="mt-2 text-xs text-masala-soft">
        Agent: {info.model_id || '-'} · Guardrail: {info.guardrail ? 'on' : 'off'} · Transcribe: {info.transcribe_language || '-'} · {info.seconds ? `${info.seconds}s` : ''}
      </p>
      <div className="mt-4 flex gap-2">
        {[['agent', 'Agent steps'], ['said', 'Heard (Transcribe)'], ['saw', 'Seen (Nova)']].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`chip px-3 py-1 text-sm ${tab === k ? 'bg-masala text-cream' : 'bg-masala/10'}`}>{l}</button>
        ))}
      </div>
      {err && <div className="mt-3 text-mirchi">{err}</div>}
      {!data && !err && <div className="mt-3 text-masala-soft">Loading...</div>}
      {data && tab === 'agent' && (
        <ol className="mt-3 max-h-96 space-y-2 overflow-auto text-sm">
          {(data.agent?.trace || []).map((t, i) => (
            <li key={i} className="rounded-lg bg-masala/5 p-2">
              <div className="font-mono text-xs"><b>{t.tool}</b>({Object.entries(t.args || {}).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(', ')})</div>
              <div className="mt-1 whitespace-pre-wrap text-xs text-masala-soft">{t.result_preview}</div>
            </li>
          ))}
        </ol>
      )}
      {data && tab === 'said' && (
        <ul className="mt-3 max-h-96 space-y-1 overflow-auto text-sm">
          {(data.transcript?.segments || []).map((s, i) => (
            <li key={i}>
              <button className="mr-2 font-mono text-xs underline decoration-dotted" onClick={() => onSeek?.(s.start)}>{fmtT(s.start)}</button>
              {s.text}
            </li>
          ))}
          {data.transcript?.segments?.length === 0 && <li className="text-masala-soft">No speech found in the audio.</li>}
        </ul>
      )}
      {data && tab === 'saw' && (
        <ul className="mt-3 max-h-96 space-y-1 overflow-auto text-sm">
          {(data.vision || []).map((o, i) => (
            <li key={i} className="flex gap-2">
              <button className="font-mono text-xs underline decoration-dotted" onClick={() => onSeek?.(o.t)}>{fmtT(o.t)}</button>
              <span>
                {o.action}
                {o.ingredient && <> · <b>{o.ingredient}</b></>}
                {o.hand_quantity_hint !== 'none' && <> · <span className="chip bg-sky-100 text-sky-800">{o.hand_quantity_hint}</span></>}
                {o.flame !== 'unknown' && <> · flame {o.flame}</>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Stat({ label, value }) {
  return (
    <div className="rounded-lg bg-masala/5 p-2">
      <div className="font-display text-xl font-bold">{value ?? '-'}</div>
      <div className="text-xs text-masala-soft">{label}</div>
    </div>
  )
}
