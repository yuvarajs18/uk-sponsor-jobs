/** The mark: a dashed stamp outline around a solid square. */
export function BrandMark({ light = false, size = 32 }: { light?: boolean; size?: number }) {
  return (
    <span aria-hidden className={`grid shrink-0 place-items-center rounded-[9px] border-2 border-dashed ${light ? 'border-white/60' : 'border-accent'}`} style={{ width: size, height: size }}>
      <span className={`rounded-[3px] ${light ? 'bg-white' : 'bg-navy'}`} style={{ width: size * 0.3, height: size * 0.3 }} />
    </span>
  )
}
