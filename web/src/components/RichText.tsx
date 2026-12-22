import { Fragment, type ReactNode } from 'react'

/** Tiny, safe renderer for the agent's text: **bold**, *italic*, line breaks and bullet lines. */
export function RichText({ text }: { text: string }) {
  const lines = text.split('\n')
  const out: ReactNode[] = []
  let list: string[] = []
  const flush = () => {
    if (list.length) {
      out.push(
        <ul key={`ul${out.length}`} className="my-2 list-disc space-y-1 pl-5">
          {list.map((l, i) => <li key={i}>{inline(l)}</li>)}
        </ul>,
      )
      list = []
    }
  }
  lines.forEach((line, i) => {
    const m = line.match(/^\s*[-*•]\s+(.*)/)
    if (m) { list.push(m[1]); return }
    flush()
    if (line.trim()) out.push(<p key={i} className="my-1.5 first:mt-0 last:mb-0">{inline(line)}</p>)
  })
  flush()
  return <>{out}</>
}

function inline(s: string): ReactNode {
  const parts = s.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g)
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) return <strong key={i} className="font-semibold">{p.slice(2, -2)}</strong>
    if (p.startsWith('*') && p.endsWith('*') && p.length > 2) return <em key={i}>{p.slice(1, -1)}</em>
    return <Fragment key={i}>{p}</Fragment>
  })
}
