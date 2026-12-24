import Copyable from './Copyable'
import Icon from './Icon'
import { useTexts } from './texts'

/** The apps' own pages about adding an MCP server: their menus change too often to describe here. */
const HELP = [
  { app: 'ChatGPT', href: 'https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-connectors' },
  { app: 'Claude', href: 'https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp' },
  { app: 'Claude Code', href: 'https://code.claude.com/docs/en/mcp' },
]

/** How to connect CEPI to an AI app, whichever it is. `url` is the MCP's address. */
export default function ConnectAssistant({ url }: { url: string }) {
  const { connecting } = useTexts()
  return (
    <div className="connecting">
      <p>{connecting.add}</p>
      <Copyable text={url} what="address" />
      <p>{connecting.help}</p>
      <div className="row-actions">
        {HELP.map(({ app, href }) => (
          <a key={app} className="button-quiet" href={href} target="_blank" rel="noreferrer">
            {app}
            <Icon name="away" />
          </a>
        ))}
      </div>
      <p className="hint">{connecting.anyApp}</p>
    </div>
  )
}
