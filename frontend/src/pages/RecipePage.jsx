import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import PipelineProgress from '../components/PipelineProgress.jsx'
import TracePanel from '../components/TracePanel.jsx'
import { IngredientList, StepList, VideoPanel } from '../components/RecipeView.jsx'
import { api } from '../lib/api.js'

const DONE = new Set(['REVIEW', 'APPROVED', 'FAILED'])

export default function RecipePage() {
  const { id } = useParams()
  const [item, setItem] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [showTrace, setShowTrace] = useState(false)
  const [shareUrl, setShareUrl] = useState(null)
  const video = useRef(null)

  const load = useCallback(() => api.getRecipe(id).then(setItem).catch((e) => setError(e.message)), [id])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!item || DONE.has(item.status)) return
    const t = setInterval(load, 3000)
    return () => clearInterval(t)
  }, [item, load])

  useEffect(() => {
    if (item?.shareToken) setShareUrl(`${window.location.origin}/s/${item.shareToken}`)
  }, [item?.shareToken])

  const seek = (t) => {
    if (!video.current || t == null) return
    video.current.currentTime = Math.max(0, t - 1)
    video.current.play?.()
    video.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  async function saveStep(index, edit) {
    const updated = await api.editStep(id, index, edit)
    setItem(updated)
  }

  async function approve() {
    setBusy(true)
    setError(null)
    try {
      setItem(await api.approve(id))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function share() {
    const { shareToken } = await api.share(id)
    const url = `${window.location.origin}/s/${shareToken}`
    setShareUrl(url)
    try {
      await navigator.clipboard.writeText(url)
    } catch {
      /* clipboard may be blocked; the link is shown anyway */
    }
  }

  if (error && !item) return <main className="mx-auto max-w-6xl p-6 text-mirchi">{error}</main>
  if (!item) return <main className="mx-auto max-w-6xl p-6 text-masala-soft">Load ho raha hai...</main>

  const recipe = item.recipe
  const openFlags = recipe ? recipe.steps.reduce((n, s) => n + s.flags.filter((f) => !f.resolved).length, 0) : 0

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6">
      <Link to="/" className="text-sm underline">← Saari recipes</Link>
      {!recipe && <PipelineProgress item={item} />}

      {recipe && (
        <>
          <section className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 className="text-4xl font-bold">{recipe.title}</h1>
              <p className="text-lg text-masala-soft">{recipe.summary}</p>
              {recipe.servings_hint && <p className="text-sm text-masala-soft">Kitne logon ke liye: “{recipe.servings_hint}”</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              {item.status === 'REVIEW' && (
                <button className="btn-primary" disabled={busy || openFlags > 0} onClick={approve} title={openFlags ? 'Pehle peele steps confirm karo' : ''}>
                  {openFlags > 0 ? `${openFlags} cheezein confirm baaki` : 'Recipe approve karo'}
                </button>
              )}
              {item.status === 'APPROVED' && <span className="chip bg-pudina/15 px-3 py-2 text-sm text-pudina">Approved</span>}
              <Link className="btn-haldi" to={`/r/${id}/cook`}>Cook Mode</Link>
              {item.status === 'APPROVED' && <button className="btn-ghost" onClick={share}>Family ke saath share</button>}
              <button className="btn-ghost" onClick={() => setShowTrace((v) => !v)}>{showTrace ? 'Saboot chhupao' : 'Kaise bana?'}</button>
            </div>
          </section>
          {shareUrl && (
            <div className="card flex flex-wrap items-center gap-2 p-3 text-sm">
              Share link (copy ho gaya): <a className="break-all underline" href={shareUrl}>{shareUrl}</a>
            </div>
          )}
          {error && <div className="rounded-lg bg-mirchi/10 p-3 text-sm text-mirchi">{error}</div>}
          {item.status === 'REVIEW' && openFlags > 0 && (
            <div className="rounded-xl bg-haldi/15 p-4">
              <b>Review karo:</b> peele border wale steps mein AI ko pakka nahi tha (jaise "thoda sa" ka matlab). Frame dekho, dadi se poochho,
              aur "Sahi hai" ya "Badlo" dabao. Sab confirm hone ke baad hi recipe approve hogi.
            </div>
          )}
          {showTrace && <TracePanel recipeId={id} recipe={recipe} onSeek={seek} />}
          <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
            <StepList recipe={recipe} frames={item.frames} onSeek={seek} onSave={saveStep} readOnly={item.status !== 'REVIEW' && item.status !== 'APPROVED'} />
            <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
              <VideoPanel ref={video} url={item.videoUrl} />
              <IngredientList recipe={recipe} onSeek={seek} />
            </aside>
          </div>
        </>
      )}
    </main>
  )
}
