import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { signInUrl } from './api'
import Film from './Film'
import { writeAmounts } from './line'
import { PUBLIC_DISHES, SAMPLE_DISHES, SAMPLE_GROCERIES } from './sample-dishes'
import { useTexts } from './texts'
import { useAppTint, useTint, weekdayTint } from './tint'

const dishPhoto = (index: number) => `/art/dish-${SAMPLE_DISHES[index].photo}.webp`

type Props = {
  notice?: ReactNode
  /** Then the buttons lead to the recipes, not to signing in. */
  signedIn?: boolean
}

/** The home page: all that a visitor sees, and what the logo leads to for someone who is signed in. */
export default function Landing({ notice, signedIn = false }: Props) {
  const t = useTexts()
  const [chosen, setChosen] = useState(1)
  const { photo, minutes, protein } = SAMPLE_DISHES[chosen]
  const { dishes, recipes, talk, list, pickUp, steps } = t.landing
  useAppTint(useTint(dishPhoto(chosen), weekdayTint(chosen)))

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [])

  return (
    <div className="landing">
      <main>
        <section className="landing-hero tinted">
          <img key={chosen} className="landing-photo" src={dishPhoto(chosen)} alt="" />
          <div className="landing-top">
            {notice}
            <h1>{t.landing.title}</h1>
            <p className="landing-lead">
              {t.landing.lead}
            </p>
            <div className="landing-actions">
              <StartButton signedIn={signedIn}>{t.landing.signIn}</StartButton>
            </div>
            {!signedIn && <p className="landing-note">{t.landing.invitation}</p>}
          </div>
          <div className="landing-dishes" role="group" aria-label={t.landing.feelLike}>
            {SAMPLE_DISHES.map((each, index) => (
              <button
                type="button"
                key={each.photo}
                aria-label={`${dishes[each.photo].name}: ${dishes[each.photo].dish}`}
                aria-pressed={index === chosen}
                onClick={() => setChosen(index)}
              >
                {dishes[each.photo].name}
                <span>{dishes[each.photo].dish}</span>
              </button>
            ))}
          </div>
          <p className="landing-dish" role="status">
            <strong>{dishes[photo].dish}</strong> {t.minutes(minutes)}, {t.nutrientAmount('protein', String(protein))}
          </p>
        </section>

        <Film />

        <section className="landing-recipes" aria-labelledby="recipes-heading">
          <div>
            <h2 id="recipes-heading">{recipes.title}</h2>
            <p>{recipes.text}</p>
          </div>
          <ul>
            {PUBLIC_DISHES.map((each) => (
              <li key={each.photo}>
                <img src={`/art/recipe-${each.photo}.webp`} alt="" width="640" height="480" loading="lazy" />
                <strong>{recipes.dishes[each.photo]}</strong>
                <span>{t.minutes(each.minutes)}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="landing-part" aria-labelledby="talk-heading">
          <div>
            <h2 id="talk-heading">{talk.title}</h2>
            <p>{talk.text}</p>
          </div>
          <Talk lines={talk.lines} />
        </section>

        <section className="landing-part landing-list" aria-labelledby="list-heading">
          <SampleList />
          <div>
            <h2 id="list-heading">{list.title}</h2>
            <p>{list.text}</p>
            <p>{list.usual}</p>
          </div>
        </section>

        <section className="landing-part" aria-labelledby="pick-up-heading">
          <div>
            <h2 id="pick-up-heading">{pickUp.title}</h2>
            <p>{pickUp.text}</p>
          </div>
          <Talk lines={pickUp.lines} />
        </section>

        <section className="landing-steps" aria-labelledby="steps-heading">
          <h2 id="steps-heading">{steps.title}</h2>
          <ol>
            {steps.list.map(({ name, text }) => (
              <li key={name}>
                <h3>{name}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="landing-end tinted">
        <h2>{t.landing.tonight}</h2>
        <StartButton signedIn={signedIn}>{t.landing.start}</StartButton>
        {!signedIn && <p>{t.landing.invitation}</p>}
        <p>
          <Link to="/privacy">{t.privacy.page}</Link>
        </p>
        <img src="/art/bag.webp" alt="" loading="lazy" />
      </footer>
    </div>
  )
}

/** Signs a visitor in, with `children` as its text; leads someone who is signed in to their recipes. */
function StartButton({ signedIn, children }: { signedIn: boolean; children: ReactNode }) {
  const t = useTexts()
  if (signedIn) {
    return (
      <Link className="button" to="/recipes">
        {t.goToRecipes}
      </Link>
    )
  }
  // A plain link: the backend redirects on to Google.
  return (
    <a className="button" href={signInUrl()}>
      {children}
    </a>
  )
}

/** A chat: the person and the assistant in turns. */
function Talk({ lines }: { lines: string[] }) {
  return (
    <div className="talk">
      {lines.map((line, index) => (
        <p key={line} className={index % 2 ? 'answered' : 'said'}>
          {line}
        </p>
      ))}
    </div>
  )
}

/** A list to try the ticks on. */
function SampleList() {
  const { label, items } = useTexts().landing.list
  const [taken, setTaken] = useState<string[]>(['avocado'])
  return (
    <ul className="card card-list" aria-label={label}>
      {SAMPLE_GROCERIES.map(({ item, amount, unit }) => (
        <li key={item}>
          <label className="tick">
            <input
              type="checkbox"
              checked={taken.includes(item)}
              onChange={(event) =>
                setTaken(event.target.checked ? [...taken, item] : taken.filter((each) => each !== item))
              }
            />
            <span>
              <strong>{items[item]}</strong>
            </span>
            <span className="tick-amount">{amount && unit ? writeAmounts([{ amount, unit }]) : ''}</span>
          </label>
        </li>
      ))}
    </ul>
  )
}
