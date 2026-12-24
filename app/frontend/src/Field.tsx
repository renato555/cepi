import type { ReactNode } from 'react'
import { useTexts } from './texts'

export function ProblemText({ id, problem }: { id: string; problem: string | undefined }) {
  if (!problem) return null
  return (
    <p className="problem" id={`${id}-problem`}>
      {problem}
    </p>
  )
}

type Props = { id: string; label: string; optional?: boolean; problem?: string; children: ReactNode }

/** A labelled input with its problem under it. */
export default function Field({ id, label, optional, problem, children }: Props) {
  const t = useTexts()
  return (
    <div className="field">
      <label htmlFor={id}>
        {label} {optional && <span className="hint">{t.optional}</span>}
      </label>
      {children}
      <ProblemText id={id} problem={problem} />
    </div>
  )
}
