/** What the advert says about visa sponsorship, drawn as an ink stamp. */
export function Stamp({ signal, size = 'md', index }: { signal: string; size?: 'sm' | 'md'; index?: number }) {
  const kind = signal === 'Mentions sponsorship' ? 'yes' : signal === 'Says NO sponsorship' ? 'no' : 'unk'
  const label = { yes: 'Sponsors visas', no: 'No sponsorship', unk: 'Licensed sponsor' }[kind]
  const sub = kind === 'unk' ? 'advert silent' : 'per advert'
  const color = { yes: 'var(--color-yes)', no: 'var(--color-no)', unk: 'var(--color-unk)' }[kind]
  return (
    <div
      className={`stamp ${index !== undefined ? 'stamp-land' : ''} shrink-0 select-none text-center font-extrabold uppercase leading-none ${
        size === 'sm' ? 'px-1.5 py-1 text-[9.5px]' : 'px-2.5 py-1.5 text-[11.5px]'
      } ${kind === 'unk' ? 'opacity-70' : ''}`}
      style={{ ['--stamp' as string]: color, ['--i' as string]: index ?? 0 }}
      aria-label={kind === 'unk' ? 'Licensed sponsor; the advert doesn’t mention sponsorship' : `Advert: ${label}`}
      title={kind === 'unk' ? 'The employer is a licensed sponsor. The advert doesn’t say whether this role is sponsored.' : `The advert says: ${label.toLowerCase()}`}
    >
      {label}
      <span className={`mt-0.5 block font-bold opacity-80 ${size === 'sm' ? 'text-[7.5px]' : 'text-[8.5px]'} tracking-[0.12em]`}>{sub}</span>
    </div>
  )
}

/** SVG filter that roughens stamp edges like real ink. Rendered once. */
export function InkFilter() {
  return (
    <svg width="0" height="0" className="absolute" aria-hidden="true">
      <filter id="ink">
        <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves={2} seed={4} />
        <feDisplacementMap in="SourceGraphic" scale={1.6} />
      </filter>
    </svg>
  )
}
