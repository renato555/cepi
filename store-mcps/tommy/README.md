# Tommy MCP

Lets your AI assistant shop at [Tommy](https://www.tommy.hr/) with you: it finds the products, compares prices and fills
your cart. **It never places an order.** You check the cart and pay yourself, on Tommy's site or in its app.

It works on its own, or together with [CEPI](../../README.md), which knows what you want to cook and what is on your
grocery list. It is for the AI apps that support [MCP](https://modelcontextprotocol.io), such as Claude, and isn't
affiliated with Tommy.

## What you can ask

- *"Put what's on my CEPI list in my Tommy cart."*
- *"Which is the cheapest olive oil per litre?"*
- *"What meat is on sale this week?"*
- *"Fill my cart with the same as last time, but without the milk."*
- *"What's in my cart, and what does it come to?"*

You can ask in any language: your assistant looks for the Croatian names.

## What it can do

| Tool | What it does |
|---|---|
| `search_items` | Finds products for a whole shopping list at once, with the price, also per kg or litre. What you bought before comes first, so you get your usual milk and not just any |
| `browse_sales` | Shows what is on sale in a category, the biggest discounts first, with the old price, the lowest one of the last 30 days, and until when it lasts |
| `view_cart` | Shows what is in your cart, and the total |
| `update_cart` | Adds, changes and removes products, in kg or pieces, and says what couldn't be added |
| `order_history` | Lists your past orders, and what was in them, to repeat one |

Prices and stock are those of your store, and products that aren't sold there right now are marked.

## Before you use it

Tommy's [terms](https://www.tommy.hr/opci-uvjeti-kupnje) say your account is accessed only through a browser on tommy.hr
or the Tommy app (2.2.9), and Tommy can close an account without warning if it suspects a breach (5.12). This server
uses your account through Tommy's API instead, so you take that risk for your own account. Decide for yourself.

## Your token

The server acts as you, with the refresh token from your own Tommy login. Search and sales work without it.

1. Log in at <https://www.tommy.hr/>.
2. Press F12 and open **Application → Cookies → https://www.tommy.hr** (in Firefox: **Storage**).
3. Copy the value of `refresh_token`.
4. In this folder, copy `.env.example` to `.env` and put the token after `TOMMY_REFRESH_TOKEN=`.

Treat it like a password: it gives access to your cart, orders and profile. Don't paste it into a chat. How long it
lasts is not known yet: if the server says Tommy rejected it, log in again and copy a new one.

## Your store

The server uses the store of your open cart. If you have no cart yet, set a store, and the first product starts a pickup
cart there. Find its code by a part of the town or the store's name:

```bash
uv run python server.py --stores split
```

Put the code (like `prod-142-zagreb-supilova`) after `TOMMY_STORE=` in `.env`. For delivery instead of pickup, choose
your address on tommy.hr once: the server then uses that cart.

## Connect it on your computer

This is the quickest way, for an AI app that runs on the same computer. You need [uv](https://docs.astral.sh/uv/) and
this repository.

**Claude Code:** in this folder, run

```bash
claude mcp add --scope user tommy -- uv run --directory "$PWD" python server.py
```

**Claude Desktop** and other apps with a settings file for MCP servers: add this, with the full path to this folder.

```json
{
  "mcpServers": {
    "tommy": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/cepi/store-mcps/tommy", "python", "server.py"]
    }
  }
}
```

## Use it from your phone

Your phone can't reach your computer, so for that you run your own copy on the internet. First create a secret key. It's
the password your AI app sends with every request. If `.env` has an empty `TOMMY_MCP_KEY=` line, remove it, then run in
this folder:

```bash
echo "TOMMY_MCP_KEY=$(openssl rand -hex 32)" >> .env
```

Then choose where it runs.

### On your own server

Any server with Docker will do. In this folder there:

```bash
docker build -t tommy-mcp .
```

```bash
docker run -d --name tommy-mcp --restart unless-stopped --env-file .env -p 127.0.0.1:8080:8080 tommy-mcp
```

Only the server itself can reach it now. Put something in front that adds HTTPS, such as
[Caddy](https://caddyserver.com/docs/quick-starts/reverse-proxy), and passes requests on to port 8080. Your address is
then `https://<domain>/mcp`. If CEPI runs there too, its web server can do that: see
[deploy/README.md](../../deploy/README.md#the-konzum-mcp).

After a change in `.env`, remove the container (`docker rm -f tommy-mcp`) and repeat the `docker run` above.

### On Cloudflare

Good if you have no server. It needs the **Workers Paid plan ($5 a month)**. Normal use should stay within what the
plan includes: about 50 hours awake a month, and the server sleeps after 10 idle minutes.

You need a Cloudflare account, [Node.js](https://nodejs.org) and
[Docker](https://docs.docker.com/get-started/get-docker/) (running). Subscribe to Workers Paid in the Cloudflare
dashboard, then in this folder:

```bash
npm install
```

```bash
npx wrangler login
```

```bash
npm run deploy
```

The last one uploads the server, with the values from `.env` stored as encrypted secrets, and prints its address, like
`https://tommy-mcp.<you>.workers.dev`. Yours is that with `/mcp` at the end. The first time, give it a few minutes to
come up; later, the first request after a break takes a few seconds longer.

After a change in `.env`, run `npm run deploy` again. `npx wrangler delete` removes the server.

### Add it to your AI app

It works with apps that can send a key with their requests. In Claude, on claude.ai, open the connectors page and choose
**+ Add → Add custom connector**:

- **URL:** your address
- **Sign-in method:** API key, and paste the part of `.env` after `TOMMY_MCP_KEY=`
- **Send as:** `Authorization: Bearer`

The connector then works in the Claude phone app too. For a new key, remove the connector and add it again.

## Good to know

- One copy is for one Tommy account: yours. Whoever has the token can act as that account, so keep `.env` safe.
- It stays light on Tommy: at most 3 requests at a time and 90 a minute, and it remembers recent results for a few minutes.
- It uses Tommy's internal interface, which isn't documented, so it can change or stop working at any time.

To work on it, `uv run pytest` runs the tests. They are offline and never touch the shop.
