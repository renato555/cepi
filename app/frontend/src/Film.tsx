import { useRef, useState } from 'react'
import Icon from './Icon'

/** The film about CEPI. It has sound, so it only plays when asked, and nothing of it is loaded before. */
export default function Film() {
  const video = useRef<HTMLVideoElement>(null)
  const [started, setStarted] = useState(false)

  function play() {
    setStarted(true)
    video.current?.focus()
    // When it can't play, the player says so itself.
    video.current?.play().catch(() => {})
  }

  return (
    <section className="landing-film" aria-labelledby="film-heading">
      <h2 id="film-heading">A week in 80 seconds</h2>
      {!started && (
        <button type="button" className="button" onClick={play}>
          <Icon name="play" />
          Watch with sound
        </button>
      )}
      <video
        ref={video}
        src="/art/film.mp4"
        poster="/art/film-poster.webp"
        width={1280}
        height={720}
        preload="none"
        playsInline
        tabIndex={-1}
        controls={started}
        onClick={started ? undefined : play}
        aria-label="Film: a recipe is agreed with Claude, the week is planned, the groceries are ticked off in the shop or put in an online shop’s cart, and the person checks out."
      />
    </section>
  )
}
