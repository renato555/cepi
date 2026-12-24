import Copyable from './Copyable'
import { useTexts } from './texts'

/** The apps' own pages about adding an MCP server: their menus change too often to describe here. */
const HELP = {
  chatgpt: 'https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-connectors',
  claude: 'https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp',
}

type Props = {
  /** The MCP's address. */
  url: string
  /** Whether to show the command for a terminal too. */
  command?: boolean
}

/** How to connect CEPI to an AI app, whichever it is. */
export default function ConnectAssistant({ url, command = false }: Props) {
  const { connecting } = useTexts()
  const linkTo = (href: string) => (text: string) => (
    <a href={href} target="_blank" rel="noreferrer">
      {text}
    </a>
  )
  return (
    <div className="connecting">
      <p>{connecting.add}</p>
      <Copyable text={url} what="address" />
      <p>{connecting.signIn}</p>
      <p>{connecting.help(linkTo(HELP.chatgpt), linkTo(HELP.claude))}</p>
      {command && (
        <>
          <p>{connecting.command}</p>
          <Copyable text={`claude mcp add --transport http --scope user cepi ${url}`} what="command" />
          <p>
            {connecting.then(
              (text) => <code>{text}</code>,
              (text) => <strong>{text}</strong>,
            )}
          </p>
        </>
      )}
    </div>
  )
}
