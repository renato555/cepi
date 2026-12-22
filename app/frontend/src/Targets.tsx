import { useLayoutEffect, useState } from 'react'
import { InvalidFormError, saveTargets, SIGN_IN_URL, SignedOutError, type SomeNutrition } from './api'
import { fromTyped, saysTheSame, toTyped } from './nutrition'
import NutritionFields from './NutritionFields'
import { explain, withoutProblem, type Problems } from './recipe-form'

type State = { kind: 'idle' | 'saving' | 'saved' } | { kind: 'failed'; message: string; signedOut: boolean }

type Props = {
  initial: SomeNutrition
  /** Called when there is, or no longer is, something to save. */
  onDirty: (dirty: boolean) => void
}

/** What the user wants to eat a day. */
export default function Targets({ initial, onDirty }: Props) {
  const [values, setValues] = useState(() => toTyped(initial))
  const [saved, setSaved] = useState(initial)
  const [state, setState] = useState<State>({ kind: 'idle' })
  const [problems, setProblems] = useState<Problems>({})
  const dirty = !saysTheSame(values, saved)
  // Before anything shows, so that leaving right after a save doesn't ask.
  useLayoutEffect(() => onDirty(dirty), [dirty, onDirty])

  async function save() {
    setState({ kind: 'saving' })
    setProblems({})
    try {
      const now = await saveTargets(fromTyped(values))
      setSaved(now)
      setValues(toTyped(now))
      setState({ kind: 'saved' })
    } catch (error) {
      if (error instanceof InvalidFormError) {
        setProblems(Object.fromEntries(error.problems.map((p) => [`target-${p.loc[0]}`, explain(p)])))
      }
      setState({
        kind: 'failed',
        message: error instanceof Error ? error.message : String(error),
        signedOut: error instanceof SignedOutError,
      })
    }
  }

  return (
    <section id="targets" aria-labelledby="targets-heading">
      <h2 id="targets-heading">Daily targets</h2>
      <p className="hint">
        What you want to eat a day. Your food log compares each day with them. Leave empty what you don't watch.
        Not sure what fits you? Ask Claude to work it out with you.
      </p>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        <NutritionFields
          id="target"
          values={values}
          problems={problems}
          onChange={(nutrient, value) => {
            if (state.kind === 'saving') return
            setValues((all) => ({ ...all, [nutrient]: value }))
            setProblems((all) => withoutProblem(all, `target-${nutrient}`))
            setState({ kind: 'idle' })
          }}
        />
        {state.kind === 'failed' && (
          <div role="alert" className="notice">
            {state.signedOut ? (
              <>
                Not saved: you have been signed out. Nothing you typed is lost.{' '}
                <a href={SIGN_IN_URL} target="_blank" rel="noreferrer">
                  Sign in again in another tab
                </a>
                , then come back here and save again.
              </>
            ) : (
              <>Not saved. {state.message}</>
            )}
          </div>
        )}
        <div className="save-row">
          <button type="submit" className="button" disabled={state.kind === 'saving' || !dirty}>
            {state.kind === 'saving' ? 'Saving…' : 'Save targets'}
          </button>
          <span role="status">{state.kind === 'saved' && 'Saved'}</span>
        </div>
      </form>
    </section>
  )
}
