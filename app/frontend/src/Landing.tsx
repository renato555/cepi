import { useState } from 'react'
import { signInUrl } from './api'
import Brand from './Brand'
import Film from './Film'
import { SAMPLE_GROCERIES, SAMPLE_WEEK } from './sample-week'
import { tintStyle, useAppTint, useTint, weekdayTint } from './tint'

const dishPhoto = (index: number) => `/art/dish-${SAMPLE_WEEK[index].produce}.webp`

/** What a signed-out visitor sees. A plain link: the backend redirects on to Google. */
export default function Landing({ error }: { error: string | null }) {
  // Tomorrow's dinner is what people wonder about; any day would do.
  const [chosen, setChosen] = useState(1)
  const { day, dish, time, protein } = SAMPLE_WEEK[chosen]
  useAppTint(useTint(dishPhoto(chosen), weekdayTint(chosen)))
  return (
    <div className="landing">
      <header className="site-header visitor">
        <Brand />
        <a className="button" href={signInUrl()}>
          Sign in
        </a>
      </header>
      <main>
        <section className="landing-hero tinted">
          <img key={chosen} className="landing-photo" src={dishPhoto(chosen)} alt="" />
          <div className="landing-top">
            {error && (
              <p role="alert" className="notice">
                {error}
              </p>
            )}
            <h1>Every day has a dinner</h1>
            <p className="landing-lead">
              Plan the week in one go, by yourself or with Claude. CEPI writes the shopping list and leaves out what
              you have at home.
            </p>
            <a className="button" href={signInUrl()}>
              Sign in with Google
            </a>
          </div>
          <div className="landing-days" role="group" aria-label="A sample week">
            {SAMPLE_WEEK.map((each, index) => (
              <button
                type="button"
                key={each.day}
                aria-label={`${each.day}: ${each.dish}`}
                aria-pressed={index === chosen}
                onClick={() => setChosen(index)}
              >
                {each.short}
                <span>{each.dish}</span>
              </button>
            ))}
          </div>
          <p className="landing-dish" role="status">
            <span className="visually-hidden">{day}: </span>
            <strong>{dish}</strong> {time}, {protein} g protein
          </p>
        </section>

        <Film />

        <section className="landing-part" aria-labelledby="talk-heading">
          <div>
            <h2 id="talk-heading">Talk it through with Claude</h2>
            <p>
              Say who’s eating, when you train and what needs using up. Claude knows your recipes and what you like,
              and saves the week when you say yes.
            </p>
          </div>
          <div className="talk">
            <p className="said">Plan dinners for this week. I train on Monday and Friday.</p>
            <p className="answered">
              Then those two get the most protein: lemon chicken with 46 g and salmon with 41 g. Shakshuka on Tuesday,
              because you have eggs to use up. Shall I save the week?
            </p>
            <p className="said">Yes, and add what’s missing to the list.</p>
            <p className="answered">Done. Seven dinners are planned and 12 things are on your list.</p>
            <div className="talk-week" aria-hidden="true">
              {SAMPLE_WEEK.map((each, index) => (
                <img key={each.day} src={dishPhoto(index)} alt="" loading="lazy" />
              ))}
            </div>
          </div>
        </section>

        <section className="landing-part landing-list" aria-labelledby="list-heading">
          <SampleList />
          <div>
            <h2 id="list-heading">Buy it all in one trip</h2>
            <p>
              Everything the week needs, and which day needs it. Tick things off in the shop, even without a signal.
            </p>
            <p>
              Rather order online? Connect your shop, let Claude find the products and fill the cart, and check out
              yourself.
            </p>
          </div>
        </section>

        <section className="landing-more" aria-label="More">
          <div>
            <h2>One table, one plan</h2>
            <p>
              Share the plan and the list with whoever you live with. Everyone sees all the recipes, and everyone’s own
              stay their own.
            </p>
          </div>
          <div>
            <h2>Your own targets</h2>
            <p>
              Claude asks about your training and works out daily targets with you. The food log shows how the day adds
              up, and only you can see it.
            </p>
          </div>
        </section>
      </main>

      <footer className="landing-end tinted">
        <h2>What’s for dinner on Thursday?</h2>
        <a className="button" href={signInUrl()}>
          Plan your week
        </a>
        <p>CEPI is by invitation for now.</p>
        <img src="/art/bag.webp" alt="" loading="lazy" />
      </footer>
    </div>
  )
}

/** A list to try the ticks on. */
function SampleList() {
  const [taken, setTaken] = useState<string[]>(['lemon'])
  return (
    <ul className="card card-list" aria-label="A sample list">
      {SAMPLE_GROCERIES.map(({ name, amount, days }) => (
        <li key={name}>
          <label className="tick">
            <input
              type="checkbox"
              checked={taken.includes(name)}
              onChange={(event) =>
                setTaken(event.target.checked ? [...taken, name] : taken.filter((each) => each !== name))
              }
            />
            <span>
              <strong>{name}</strong>
            </span>
            <span className="tick-amount">{amount}</span>
          </label>
          <span className="needed-on">
            {days.map((index) => (
              <span key={index} className="tinted" style={tintStyle(weekdayTint(index))}>
                {SAMPLE_WEEK[index].short}
              </span>
            ))}
          </span>
        </li>
      ))}
    </ul>
  )
}
