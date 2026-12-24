import { useState } from 'react'
import { signInUrl } from './api'
import Brand from './Brand'
import { SAMPLE_GROCERIES, SAMPLE_WEEK } from './sample-week'
import { useAppTint, useTint, weekdayTint } from './tint'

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
              CEPI remembers the recipes you like and what you always buy. Stock up once a week with Claude, then decide
              each day what to cook.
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

        <section className="landing-part" aria-labelledby="talk-heading">
          <div>
            <h2 id="talk-heading">Order once a week with Claude</h2>
            <p>
              Say what you’d like to cook. Claude knows your recipes and what you always buy, asks what you have, and puts
              the rest on your list.
            </p>
          </div>
          <div className="talk">
            <p className="said">Let’s order groceries. I want to make the lemon chicken.</p>
            <p className="answered">
              That takes chicken, lemon, orzo and dill. Which do you have? And you usually buy milk, eggs and coffee: do you
              need any?
            </p>
            <p className="said">We have orzo. Add milk and coffee.</p>
            <p className="answered">Done. Chicken, lemon, dill, milk and coffee are on your list.</p>
          </div>
        </section>

        <section className="landing-part landing-list" aria-labelledby="list-heading">
          <SampleList />
          <div>
            <h2 id="list-heading">Buy it all in one trip</h2>
            <p>
              One list for everyone at home, sorted the way the shop is. Tick things off as you go, even without a signal.
            </p>
            <p>
              Rather order online? Connect your shop, let Claude find the products and fill the cart, and check out
              yourself.
            </p>
          </div>
        </section>

        <section className="landing-more" aria-label="More">
          <div>
            <h2>One kitchen, one list</h2>
            <p>
              Share the list with whoever you live with. Everyone sees all the recipes, and everyone’s own
              stay their own.
            </p>
          </div>
          <div>
            <h2>Food that fits your day</h2>
            <p>
              Claude estimates calories and protein for the recipes it saves. Find the quick, light and high-protein ones
              with one tap.
            </p>
          </div>
        </section>
      </main>

      <footer className="landing-end tinted">
        <h2>What’s for dinner tonight?</h2>
        <a className="button" href={signInUrl()}>
          Get started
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
      {SAMPLE_GROCERIES.map(({ name, amount }) => (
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
        </li>
      ))}
    </ul>
  )
}
