import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { fetchConnectedApps, SignedOutError, type ConnectedApps } from './api'
import ConnectAssistant from './ConnectAssistant'
import Copyable from './Copyable'
import { useTexts } from './texts'

/** For someone without recipes: that CEPI is used by talking to an AI assistant, and how to begin. */
export default function StartGuide({ onSignedOut }: { onSignedOut: () => void }) {
  const { start } = useTexts()
  const [connected, setConnected] = useState<ConnectedApps | 'loading' | 'failed'>('loading')

  useEffect(() => {
    let current = true
    fetchConnectedApps()
      .then((found) => current && setConnected(found))
      .catch((error: unknown) => {
        if (!current) return
        if (error instanceof SignedOutError) onSignedOut()
        else setConnected('failed')
      })
    return () => {
      current = false
    }
  }, [onSignedOut])

  return (
    <>
      <section className="empty">
        <h2>{start.title}</h2>
        <p>{start.text}</p>
      </section>
      {connected !== 'loading' && (
        <ol className="steps start-steps">
          <li>
            <div>
              <h3>{start.connect}</h3>
              {connected === 'failed' ? (
                <p>{start.inSettings((text) => <Link to="/settings">{text}</Link>)}</p>
              ) : connected.apps.length > 0 ? (
                <p>{start.isConnected}</p>
              ) : (
                <ConnectAssistant url={connected.mcp_url} />
              )}
            </div>
          </li>
          <li>
            <div>
              <h3>{start.ask}</h3>
              <p>{start.askText}</p>
              <Copyable text={start.message} what="message" />
            </div>
          </li>
        </ol>
      )}
    </>
  )
}
