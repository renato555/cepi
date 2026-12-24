import { useEffect, useState } from 'react'
import Icon from './Icon'
import { useTexts } from './texts'

/** A text to take elsewhere, with a button that copies it. */
export default function Copyable({ text, what }: { text: string; what: 'link' | 'address' | 'command' | 'message' }) {
  const { copy } = useTexts()
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  return (
    <div className="copyable">
      <code>{text}</code>
      <button
        type="button"
        aria-label={copied ? copy.copied : copy[what]}
        // Without permission nothing happens, and the text can still be selected.
        onClick={() => navigator.clipboard?.writeText(text).then(() => setCopied(true), () => {})}
      >
        <Icon name={copied ? 'check' : 'copy'} />
        {copied ? copy.copied : copy.copy}
      </button>
    </div>
  )
}
