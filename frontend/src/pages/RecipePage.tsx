import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { useAccess } from '../access'
import { RecipeCard } from '../components/RecipeCard'
import { RatingSheet } from '../components/RatingSheet'
import type { RackView, Recipe } from '../types'
import { useDials } from '../useDials'

export function RecipePage() {
  const { ref } = useParams()
  const navigate = useNavigate()
  const { authed } = useAccess()
  const [recipe, setRecipe] = useState<Recipe | null>(null)
  const [rack, setRack] = useState<RackView | null>(null)
  const [rating, setRating] = useState(false)
  const [error, setError] = useState('')
  // What the share button has to say: "copied", or the link to copy by hand.
  const [shared, setShared] = useState('')
  const [photoError, setPhotoError] = useState('')
  const [dials, setDials] = useDials()
  // Taps on + land faster than responses; only the latest one may paint.
  const latest = useRef(0)

  useEffect(() => {
    api.rack().then(setRack).catch(() => setRack(null))
  }, [])

  useEffect(() => {
    if (!ref) return
    setError('')
    setShared('')
    setPhotoError('')
    const ticket = ++latest.current
    // The old card stays up while the new numbers are fetched, so the page
    // does not blank between taps; the amounts snap when they arrive.
    api.recipe(ref, dials)
      .then((r) => {
        if (ticket !== latest.current) return
        setRecipe(r)
        // An id link (`/recipe/48`) becomes the slug, so the address bar is
        // already the thing worth sending.
        if (r.slug && ref !== r.slug) {
          navigate(`/recipe/${r.slug}${window.location.search}`, { replace: true })
        }
      })
      .catch((e) => setError(String(e.message)))
  }, [ref, dials, navigate])

  if (error) return <div className="page"><p className="error">{error}</p></div>
  if (!recipe) return <div className="page"><p className="muted">Loading…</p></div>

  // The dials ride along, so the link opens the recipe as it is being cooked.
  async function share(title: string) {
    const base = recipe?.share_url ?? `${window.location.origin}/recipe/${recipe?.slug}`
    const url = base + window.location.search
    try {
      if (navigator.share) await navigator.share({ title, url })
      else {
        await navigator.clipboard.writeText(url)
        setShared('Link copied')
      }
    } catch (e) {
      // Closing the share sheet is not a failure. Anything else (no clipboard
      // on a plain-http tailnet address) shows the link to copy by hand.
      if ((e as Error).name !== 'AbortError') setShared(url)
    }
  }

  // Only ever onto the recipe it was sent for, however long the upload took.
  async function changePhoto(id: number, send: Promise<{ photo: string | null }>) {
    setPhotoError('')
    try {
      const { photo } = await send
      setRecipe((r) => (r && r.id === id ? { ...r, photo } : r))
    } catch (e) {
      setPhotoError((e as Error).message)
    }
  }

  return (
    <div className="page recipe-page">
      <div className="recipe-bar">
        <Link to={recipe.item ? `/cookbook/${recipe.item.slug}` : '/cookbook'}>
          ‹ {recipe.item?.label ?? 'Cookbook'}
        </Link>
        <button type="button" onClick={() => share(recipe.title)}>Share</button>
      </div>
      {shared && (shared.startsWith('http')
        ? <input className="share-url" readOnly value={shared} aria-label="Recipe link"
                 onFocus={(e) => e.target.select()} />
        : <p className="muted small" role="status">{shared}</p>)}

      {recipe.photo && <img className="dish-photo" src={recipe.photo} alt={recipe.title} />}
      {authed && (
        <div className="photo-actions">
          <label className="link">
            {recipe.photo ? 'Replace photo' : 'Add photo'}
            <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-file"
                   onChange={(e) => {
                     const file = e.target.files?.[0]
                     e.target.value = ''
                     if (file) changePhoto(recipe.id, api.setPhoto(recipe.id, file))
                   }} />
          </label>
          {recipe.photo && (
            <button type="button" className="link"
                    onClick={() => changePhoto(recipe.id, api.removePhoto(recipe.id))}>
              Remove photo
            </button>
          )}
        </div>
      )}
      {photoError && <p className="error">{photoError}</p>}

      <RecipeCard payload={recipe.payload} rack={rack}
                  rated={!!recipe.rating} onDials={setDials}
                  onRate={authed ? () => setRating(true) : undefined} />

      {recipe.rating && (
        <p className="rated-note">
          {authed ? 'You gave this' : 'Rated'} {recipe.rating.overall}/10
          {recipe.rating.notes ? ` — “${recipe.rating.notes}”` : ''}
        </p>
      )}

      {rating && (
        <RatingSheet
          existing={recipe.rating}
          onClose={() => setRating(false)}
          onSubmit={async (body) => {
            // Only the rating: the response is the stored recipe, which would
            // throw away whatever the dials are set to.
            const rated = await api.rate(recipe.id, body)
            setRecipe((r) => (r ? { ...r, rating: rated.rating } : rated))
          }}
        />
      )}
    </div>
  )
}
