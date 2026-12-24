# CEPI

CEPI keeps your recipes, what you like to eat and what you usually buy, and gives them to your AI assistant. Tell it what
you feel like, and the groceries for it are on your list.

![CEPI's home page: "Cook what you like", next to a pan of shakshuka](docs/images/home.webp)

It is a web app and an [MCP](https://modelcontextprotocol.io) server, for AI apps that support MCP, such as Claude or
ChatGPT. CEPI itself calls no language model: the thinking is your assistant's.

- **Recipes:** your assistant writes them down in one format, with calories and protein if you like. In the app you
  search, filter, correct and share them.
- **Groceries:** one list, sorted the way a shop is, that works without a signal. A recipe adds what you don't have, and
  what you usually buy is one tap away.
- **Preferences:** a text about what you like, can't eat and how you cook. Your assistant reads it before it suggests
  something, and you can correct it.
- **Household:** people who cook together see each other's recipes and share one list.
- **English and Croatian**, on a phone and on a computer.

There is no meal plan and no food log, on purpose.

## Try it on your computer

You need Linux or macOS, [Docker](https://docs.docker.com/get-started/get-docker/) (running),
[uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org) 24 and Python 3.

1. **Get a Google client**, because people sign in with Google. In the
   [Google Cloud Console](https://console.cloud.google.com/) → Google Auth Platform, create an External app, add yourself
   as a test user, and create a client of the type **Web application** with this redirect URI:
   `http://localhost:5200/api/auth/google/callback`
2. **Put it in `.dev/secrets.env`**, in the root of the repository. Git ignores that file.

   ```
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   ALLOWED_EMAILS=you@gmail.com
   ```

   With a `GEMINI_API_KEY` too, CEPI can generate photos of recipes. Google charges for each.
3. **Start it.** This starts PostgreSQL in Docker, installs what is needed and runs the app:

   ```bash
   python3 .claude/skills/dev-start/cepi_env.py start
   ```

   Then open <http://localhost:5200>. `stop` instead of `start` stops it.

An AI app on the same computer, such as Claude Code, can already use it, at `http://localhost:5200/mcp`. For one on your
phone or on the web, CEPI has to be on the internet.

## Host it yourself

It runs on one small server, for you and whoever you invite. [deploy/README.md](deploy/README.md) has the steps.

## Connect your AI assistant

Add `https://<your domain>/mcp` as a connector in your AI app, and sign in. The Settings page shows the address, with links
to how ChatGPT, Claude and Claude Code do it.

## Shops

Two more MCP servers let your assistant search a Croatian supermarket and fill your cart. They never place an order. CEPI
doesn't need them, and they work without CEPI.

- [Konzum](store-mcps/konzum/README.md)
- [Tommy](store-mcps/tommy/README.md)

You run them yourself, with your own account. They aren't affiliated with the shops and use interfaces that aren't
documented, so they can stop working at any time. Read the shop's terms first.

## Work on it

| Folder | What it is |
|---|---|
| `app/backend` | Python, FastAPI, PostgreSQL; also the MCP server |
| `app/frontend` | React, TypeScript, Vite |
| `store-mcps` | The MCP servers for shops |
| `deploy` | Running it on a server |
| `docs/plans` | How the larger features were planned |

[CLAUDE.md](CLAUDE.md) explains how everything works and why. It is written for Claude Code, which built most of CEPI, and is
just as useful for people. Run the tests after CEPI has been started once:

```bash
cd app/backend && uv run pytest
```

```bash
cd app/frontend && npm test
```

## License

[MIT](LICENSE)
