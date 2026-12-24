import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { PUBLIC_LIST, signInUrl } from './api'
import { writeAmounts } from './line'
import PublicSample from './PublicSample'
import { SAMPLE_DISHES, SAMPLE_GROCERIES } from './sample-dishes'
import { useTexts } from './texts'
import { useAppTint, useTint, weekdayTint } from './tint'

const dishPhoto = (index: number) => `/art/dish-${SAMPLE_DISHES[index].photo}.webp`

/** What a signed-out visitor sees. A plain link: the backend redirects on to Google. */
export default function Landing({ notice }: { notice?: ReactNode }) {
  const t = useTexts()
  const [chosen, setChosen] = useState(1)
  const { photo, minutes, protein } = SAMPLE_DISHES[chosen]
  const { dishes, talk, list, sample, kitchen, food } = t.landing
  useAppTint(useTint(dishPhoto(chosen), weekdayTint(chosen)))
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
              <a className="button" href={signInUrl()}>
                {t.landing.signIn}
              </a>
              <Link className="button-quiet" to={PUBLIC_LIST}>
                {t.landing.browse}
              </Link>
            </div>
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

        <section className="landing-part" aria-labelledby="talk-heading">
          <div>
            <h2 id="talk-heading">{talk.title}</h2>
            <p>{talk.text}</p>
          </div>
          <div className="talk">
            <p className="said">{talk.ask}</p>
            <p className="answered">{talk.answer}</p>
            <p className="said">{talk.reply}</p>
            <p className="answered">{talk.done}</p>
          </div>
        </section>

        <section className="landing-part landing-list" aria-labelledby="list-heading">
          <SampleList />
          <div>
            <h2 id="list-heading">{list.title}</h2>
            <p>{list.text}</p>
            <p>{list.online}</p>
          </div>
        </section>

        <PublicSample
          title={sample.title}
          lead={sample.lead}
        />

        <section className="landing-more" aria-label={t.landing.more}>
          <div>
            <h2>{kitchen.title}</h2>
            <p>{kitchen.text}</p>
          </div>
          <div>
            <h2>{food.title}</h2>
            <p>{food.text}</p>
          </div>
        </section>
      </main>

      <footer className="landing-end tinted">
        <h2>{t.landing.tonight}</h2>
        <a className="button" href={signInUrl()}>
          {t.landing.start}
        </a>
        <p>{t.landing.invitation}</p>
        <img src="/art/bag.webp" alt="" loading="lazy" />
      </footer>
    </div>
  )
}

/** A list to try the ticks on. */
function SampleList() {
  const { label, items } = useTexts().landing.list
  const [taken, setTaken] = useState<string[]>(['lemon'])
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
