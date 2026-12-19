import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Uploader from '../components/Uploader.jsx'
import { api } from '../lib/api.js'
import { STATUS_LABEL } from '../lib/format.js'

const STATUS_CLS = {
  REVIEW: 'bg-haldi/20 text-haldi-dark',
  APPROVED: 'bg-pudina/15 text-pudina',
  FAILED: 'bg-mirchi/10 text-mirchi',
}

export default function Home() {
  const [recipes, setRecipes] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.listRecipes().then((d) => setRecipes(d.recipes)).catch((e) => setError(e.message))
  }, [])

  return (
    <main className="mx-auto max-w-6xl px-4 py-8">
      <section className="mb-8 grid gap-6 md:grid-cols-2 md:items-center">
        <div>
          <h1 className="text-4xl font-bold leading-tight md:text-5xl">Ghar ka andaaz,<br />ab recipe mein.</h1>
          <p className="mt-3 text-lg text-masala-soft">
            Upload a video of any home cook (Dadi, Nani, Maa) making a dish. Andaaz Se listens (Amazon Transcribe), watches
            (Nova 2 Lite) and lines the two up into a step-by-step recipe a first-timer can follow. Vague amounts like
            "thoda sa ghee" are turned into measures by fixed rules, and you confirm anything unsure.
          </p>
        </div>
        <Uploader />
      </section>

      <h2 className="mb-3 text-2xl font-bold">My recipes</h2>
      {error && <div className="text-mirchi">{error}</div>}
      {recipes === null && !error && <div className="text-masala-soft">Loading...</div>}
      {recipes?.length === 0 && <div className="text-masala-soft">No recipes yet. Upload your first video above.</div>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {recipes?.map((r) => (
          <Link key={r.recipeId} to={`/r/${r.recipeId}`} className="card overflow-hidden transition hover:-translate-y-0.5 hover:shadow-md">
            <div className="aspect-video bg-masala/5">
              {r.posterUrl && <img src={r.posterUrl} alt="" className="h-full w-full object-cover" />}
            </div>
            <div className="p-4">
              <div className="font-display text-lg font-semibold">{r.title}</div>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
                <span className={`chip ${STATUS_CLS[r.status] || 'bg-masala/10'}`}>{STATUS_LABEL[r.status] || r.status}</span>
                {r.stepCount ? <span className="text-masala-soft">{r.stepCount} steps</span> : null}
                {r.status === 'REVIEW' && r.openFlags > 0 && <span className="text-haldi-dark">{r.openFlags} left to confirm</span>}
              </div>
            </div>
          </Link>
        ))}
      </div>
    </main>
  )
}
