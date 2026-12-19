import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, uploadToS3 } from '../lib/api.js'

const MAX_SECONDS = 420

function readDuration(file) {
  return new Promise((resolve) => {
    const v = document.createElement('video')
    v.preload = 'metadata'
    v.onloadedmetadata = () => {
      URL.revokeObjectURL(v.src)
      resolve(v.duration)
    }
    v.onerror = () => resolve(null)
    v.src = URL.createObjectURL(file)
  })
}

export default function Uploader() {
  const input = useRef(null)
  const nav = useNavigate()
  const [file, setFile] = useState(null)
  const [duration, setDuration] = useState(null)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState(null)
  const [drag, setDrag] = useState(false)

  async function pick(f) {
    setError(null)
    if (!f) return
    if (!f.type.startsWith('video/')) return setError('This is not a video file')
    if (f.size > 500 * 1024 * 1024) return setError('The video must be smaller than 500 MB')
    const d = await readDuration(f)
    if (d && d > MAX_SECONDS) return setError(`The video is ${Math.round(d / 60)} minutes long. Keep it under 7 minutes.`)
    setFile(f)
    setDuration(d)
  }

  async function start() {
    try {
      setError(null)
      setProgress(0)
      const { recipeId, upload } = await api.createRecipe(file)
      await uploadToS3(upload, file, setProgress)
      nav(`/r/${recipeId}`)
    } catch (e) {
      setError(e.message)
      setProgress(null)
    }
  }

  return (
    <div className="card p-6">
      <h2 className="text-2xl font-bold">Upload a cooking video</h2>
      <p className="mb-4 text-masala-soft">
        Record anyone at home cooking a dish on a phone, talking in Hindi or Hinglish as they cook. Up to 7 minutes.
      </p>
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]) }}
        onClick={() => input.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${drag ? 'border-haldi bg-haldi/10' : 'border-masala/20 hover:border-haldi'}`}
      >
        <div className="text-lg font-semibold">{file ? file.name : 'Drop the video here or click to choose'}</div>
        <div className="text-sm text-masala-soft">
          {file ? `${(file.size / 1048576).toFixed(1)} MB${duration ? ` · ${Math.floor(duration / 60)}:${String(Math.round(duration % 60)).padStart(2, '0')} min` : ''}` : 'MP4 or MOV (iPhone), max 500 MB'}
        </div>
        <input ref={input} type="file" accept="video/*" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
      </div>
      {progress !== null && (
        <div className="mt-4">
          <div className="h-2 overflow-hidden rounded-full bg-masala/10">
            <div className="h-full bg-haldi transition-all" style={{ width: `${Math.round(progress * 100)}%` }} />
          </div>
          <div className="mt-1 text-sm text-masala-soft">Upload: {Math.round(progress * 100)}%</div>
        </div>
      )}
      {error && <div className="mt-3 rounded-lg bg-mirchi/10 px-3 py-2 text-sm text-mirchi">{error}</div>}
      <button className="btn-primary mt-4 w-full" disabled={!file || progress !== null} onClick={start}>
        Make the recipe
      </button>
    </div>
  )
}
