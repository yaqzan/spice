import type { RecipePayload } from '../types'

const Skillet = () => (
  <svg viewBox="0 0 150 108" aria-hidden="true">
    <circle className="pan-rim" cx="56" cy="54" r="50" fill="#2b2b29" />
    <circle cx="56" cy="54" r="41" fill="#161615" stroke="#3d3d3a" strokeWidth="2" />
    <rect className="pan-rim" x="103" y="46" width="44" height="16" rx="8" fill="#2b2b29" />
    <circle cx="136" cy="54" r="3.5" fill="#161615" />
  </svg>
)

const Wok = () => (
  <svg viewBox="0 0 150 108" aria-hidden="true">
    <circle className="pan-rim" cx="56" cy="54" r="50" fill="#6b6257" />
    <circle cx="56" cy="54" r="36" fill="#4d463d" />
    <circle cx="56" cy="54" r="19" fill="#35302a" />
    <rect x="104" y="48" width="14" height="12" fill="#4d463d" />
    <rect className="pan-rim" x="115" y="46" width="33" height="16" rx="8" fill="#8a6a42" />
  </svg>
)

const PANS = [
  { kind: 'cast_iron', label: 'Cast iron', Picture: Skillet },
  { kind: 'wok', label: 'Wok', Picture: Wok },
] as const

/** Both of the kitchen's pans, the one to grab lit. A pot that is neither is
 *  just named. Which is which is decided in spice/pans.py. */
export function Pan({ payload }: { payload: RecipePayload }) {
  const { pan_kind: kind, pan_name: name } = payload
  if (!kind) return name ? <p className="pan-other">{name}</p> : null
  return (
    <ul className="pans" aria-label="Pan">
      {PANS.map(({ kind: each, label, Picture }) => (
        <li key={each} className={each === kind ? 'on' : ''} aria-current={each === kind || undefined}>
          <Picture />
          <span>{label}</span>
        </li>
      ))}
    </ul>
  )
}
