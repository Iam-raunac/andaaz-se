import { parseError } from '../lib/format.js'

// Stages of the Step Functions pipeline, shown live while the recipe is being made.
const STAGES = [
  { key: 'upload', title: 'Upload', sub: 'Video goes to S3' },
  { key: 'extract', title: 'Split', sub: 'Audio + sharpest frames (Lambda, ffmpeg)' },
  { key: 'listen', title: 'Listen', sub: 'Amazon Transcribe, Hindi (hi-IN)' },
  { key: 'watch', title: 'Watch', sub: 'Nova 2 Lite on Bedrock, every frame' },
  { key: 'write', title: 'Line up', sub: 'Strands Agent matches what was said to what was seen' },
  { key: 'review', title: 'Your review', sub: 'Check unsure amounts with the cook' },
]

function stageState(item, key) {
  const s = item.status
  const order = ['UPLOAD_PENDING', 'EXTRACTING', 'ANALYSING', 'WRITING', 'REVIEW', 'APPROVED']
  const idx = order.indexOf(s)
  const done = (k) => {
    switch (k) {
      case 'upload': return idx >= 1
      case 'extract': return idx >= 2
      case 'listen': return idx >= 3 || item.progress?.listen === 'DONE'
      case 'watch': return idx >= 3 || item.progress?.watch === 'DONE'
      case 'write': return idx >= 4
      case 'review': return s === 'APPROVED'
      default: return false
    }
  }
  if (done(key)) return 'done'
  const active = {
    upload: s === 'UPLOAD_PENDING',
    extract: s === 'EXTRACTING',
    listen: s === 'ANALYSING',
    watch: s === 'ANALYSING',
    write: s === 'WRITING',
    review: s === 'REVIEW',
  }[key]
  if (s === 'FAILED') return 'idle'
  return active ? 'active' : 'idle'
}

export default function PipelineProgress({ item }) {
  return (
    <div className="card p-5">
      <h2 className="mb-4 text-xl font-bold">
        {item.status === 'FAILED' ? 'Something went wrong' : 'Making your recipe...'}
      </h2>
      <ol className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {STAGES.map((st, i) => {
          const state = stageState(item, st.key)
          return (
            <li key={st.key} className={`rounded-xl p-3 ring-1 ${state === 'done' ? 'bg-pudina/10 ring-pudina/30' : state === 'active' ? 'bg-haldi/15 ring-haldi' : 'ring-masala/10'}`}>
              <div className="flex items-center gap-2">
                <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${state === 'done' ? 'bg-pudina text-white' : state === 'active' ? 'animate-pulse bg-haldi text-masala' : 'bg-masala/10'}`}>
                  {state === 'done' ? '✓' : i + 1}
                </span>
                <span className="font-semibold">{st.title}</span>
              </div>
              <div className="mt-1 text-xs text-masala-soft">{st.sub}</div>
            </li>
          )
        })}
      </ol>
      {item.status === 'FAILED' && (
        <div className="mt-4 rounded-lg bg-mirchi/10 p-3 text-sm text-mirchi">
          {parseError(item.error) || 'The pipeline failed. Check the execution in the Step Functions console.'}
        </div>
      )}
      {item.status === 'UPLOAD_PENDING' && (
        <p className="mt-3 text-sm text-masala-soft">If the upload stopped halfway, go back and upload the video again.</p>
      )}
    </div>
  )
}
