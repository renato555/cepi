# CEPI on your computer

For trying CEPI out or changing it. To use it from your phone or with an AI app on the web, it has to be
[on a server](../deploy/README.md).

## Start it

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

An AI app on the same computer, such as Claude Code, can use it at `http://localhost:5200/mcp`.

## Change it

| Folder | What it is |
|---|---|
| `app/backend` | Python, FastAPI, PostgreSQL; also the MCP server |
| `app/frontend` | React, TypeScript, Vite |
| `store-mcps` | The MCP servers for shops |
| `deploy` | Running it on a server |
| `docs/plans` | How the larger features were planned |

[CLAUDE.md](../CLAUDE.md) explains how everything works and why. It is written for Claude Code, which built most of CEPI,
and is just as useful for people. CEPI itself calls no language model: the thinking is the assistant's.

Run the tests after CEPI has been started once:

```bash
cd app/backend && uv run pytest
```

```bash
cd app/frontend && npm test
```
