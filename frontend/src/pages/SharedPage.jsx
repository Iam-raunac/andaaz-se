import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { IngredientList, StepList } from '../components/RecipeView.jsx'
import { api } from '../lib/api.js'

export default function SharedPage() {
  const { token } = useParams()
  const [item, setItem] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.getShared(token).then(setItem).catch((e) => setError(e.message))
  }, [token])

  if (error) return <main className="mx-auto max-w-4xl p-6 text-mirchi">{error}</main>
  if (!item) return <main className="mx-auto max-w-4xl p-6 text-masala-soft">Load ho raha hai...</main>
  const recipe = item.recipe
  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="chip bg-pudina/15 text-pudina">Family recipe · confirmed</div>
          <h1 className="mt-2 text-4xl font-bold">{recipe.title}</h1>
          <p className="text-lg text-masala-soft">{recipe.summary}</p>
        </div>
        <Link className="btn-haldi" to={`/s/${token}/cook`}>Cook Mode</Link>
      </section>
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <StepList recipe={recipe} frames={item.frames} readOnly />
        <aside><IngredientList recipe={recipe} /></aside>
      </div>
    </main>
  )
}
