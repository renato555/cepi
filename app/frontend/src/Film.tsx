import { useRef, useState } from 'react'
import Icon from './Icon'
import { useLanguage } from './language'
import { useTexts } from './texts'

/** The film about CEPI, in the app's language. It has music, so it only plays when asked, and isn't loaded before. */
export default function Film() {
  const { film } = useTexts().landing
  const language = useLanguage()
  const video = useRef<HTMLVideoElement>(null)
  const [started, setStarted] = useState<string | null>(null)
  const playing = started === language

  function play() {
    setStarted(language)
    video.current?.focus()
    // When it can't play, the player says so itself.
    video.current?.play().catch(() => {})
  }

  return (
    <section className="landing-film" aria-labelledby="film-heading">
      <h2 id="film-heading">{film.title}</h2>
      {!playing && (
        <button type="button" className="button" onClick={play}>
          <Icon name="play" />
          {film.play}
        </button>
      )}
      <video
        key={language}
        ref={video}
        src={`/art/film-${language}.mp4`}
        poster={`/art/film-${language}.webp`}
        width={1280}
        height={720}
        preload="none"
        playsInline
        tabIndex={-1}
        controls={playing}
        onClick={playing ? undefined : play}
        aria-label={film.label}
      />
    </section>
  )
}
