import { forwardRef } from 'react'
import StepCard from './StepCard.jsx'
import Quantity from './Quantity.jsx'

export function IngredientList({ recipe, onSeek }) {
  return (
    <section className="card p-5">
      <h2 className="mb-3 text-xl font-bold">Ingredients</h2>
      <ul className="space-y-2">
        {recipe.ingredients.map((ing, i) => (
          <li key={i} className="border-b border-masala/5 pb-2 last:border-0">
            <div className="font-semibold">{ing.ingredient}</div>
            {ing.quantities.map((q, j) => (
              <div key={j} className="text-sm"><Quantity q={q} onSeek={onSeek} compact /></div>
            ))}
          </li>
        ))}
      </ul>
    </section>
  )
}

export const VideoPanel = forwardRef(function VideoPanel({ url }, ref) {
  if (!url) return null
  return (
    <div className="card overflow-hidden">
      <video ref={ref} src={url} controls playsInline className="max-h-[60vh] w-full bg-black" />
    </div>
  )
})

export function StepList({ recipe, frames, onSeek, onSave, readOnly }) {
  return (
    <div className="space-y-4">
      {recipe.steps.map((s) => (
        <StepCard key={s.index} step={s} frames={frames} onSeek={onSeek} onSave={onSave} readOnly={readOnly} />
      ))}
    </div>
  )
}
