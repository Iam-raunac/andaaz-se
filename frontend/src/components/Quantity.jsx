import { SOURCE } from '../lib/format.js'

export default function Quantity({ q, onSeek, compact }) {
  const src = SOURCE[q.source] || SOURCE.none
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span className="font-semibold">{q.display}</span>
      {q.metric && !compact && <span className="text-xs text-masala-soft">({q.metric})</span>}
      <span className={`chip ${src.cls}`} title={`${src.help}${q.rule_id ? ` · ${q.rule_id}` : ''}${q.explanation ? ` · ${q.explanation}` : ''}`}>
        {src.label}
      </span>
      {q.needs_confirmation && <span className="chip bg-haldi text-masala">Please confirm</span>}
      {!compact && q.evidence_quote && (
        <span className="text-xs italic text-masala-soft" title="The exact words from the transcript">“{q.evidence_quote}”</span>
      )}
      {!compact && onSeek && q.evidence_frame_t != null && (
        <button className="text-xs underline decoration-dotted" onClick={() => onSeek(q.evidence_frame_t)}>
          see frame
        </button>
      )}
    </span>
  )
}
