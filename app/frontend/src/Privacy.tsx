import { useEffect, useState } from 'react'
import { fetchContact } from './api'
import { useTexts } from './texts'
import { useTitle } from './use-title'

/** `/privacy`: what CEPI keeps about people, for everyone. It has to change with what CEPI keeps. */
export default function Privacy() {
  const { privacy } = useTexts()
  const [contact, setContact] = useState<string | null>(null)
  useTitle(privacy.page)

  useEffect(() => {
    window.scrollTo(0, 0)
    let current = true
    // Without an address the page says to ask who runs this CEPI.
    fetchContact()
      .then((email) => current && setContact(email))
      .catch(() => {})
    return () => {
      current = false
    }
  }, [])

  return (
    <main className="page form-page settings">
      <h1>{privacy.page}</h1>
      <p>{privacy.lead}</p>
      {privacy.parts.map(({ title, lines }) => (
        <section key={title}>
          <h2>{title}</h2>
          <ul>
            {lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      ))}
      <section>
        <h2>{privacy.rights}</h2>
        <p>{privacy.rightsText}</p>
        <p>{contact ? privacy.write(<a href={`mailto:${contact}`}>{contact}</a>) : privacy.ask}</p>
      </section>
    </main>
  )
}
