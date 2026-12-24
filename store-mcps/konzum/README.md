# Konzum MCP

Lets your AI assistant shop at [Konzum](https://www.konzum.hr/web/) with you: it finds the products, compares prices and
fills your cart. **It never places an order.** You check the cart and pay yourself, on Konzum's site or in its app.

It works on its own, or together with [CEPI](../../README.md), which knows what you want to cook and what is on your
grocery list. It is for the AI apps that support [MCP](https://modelcontextprotocol.io), such as Claude, and isn't
affiliated with Konzum.

## What you can ask

- *"Put what's on my CEPI list in my Konzum cart."*
- *"Which is the cheapest olive oil per litre?"*
- *"What meat is on sale this week?"*
- *"Fill my cart with the same as last time, but without the milk."*
- *"What's in my cart, and what does it come to?"*

You can ask in any language: your assistant looks for the Croatian names.

## What it can do

| Tool | What it does |
|---|---|
| `search_items` | Finds products for a whole shopping list at once, with the price, also per kg or litre. What you bought before comes first, so you get your usual milk and not just any |
| `browse_sales` | Shows what is on sale, by category, with the lowest price of the last 30 days, so that you see whether a deal is a real one. Also the deals for MultiPlus card holders |
| `view_cart` | Shows what is in your cart, and the total |
| `update_cart` | Adds, changes and removes products, in kg or pieces, and says what couldn't be added |
| `order_history` | Lists your past orders, and what was in them, to repeat one |

Whether something is in stock at your delivery address only shows when it goes into the cart. Your assistant can then
offer something else.

## Your token

The server acts as you, with a token from your own Konzum account. Search and sales work without it.

1. Log in at <https://www.konzum.hr/web/>.
2. View the page source and search for `Spree.api_key`. The token is the text in quotes.
3. In this folder, copy `.env.example` to `.env` and put the token after `KONZUM_TOKEN=`.

Treat it like a password: it gives access to your cart and orders, and we know of no sure way to revoke it. Don't paste
it into a chat. It can stop working without notice; then get a new one the same way.

## Connect it on your computer

This is the quickest way, for an AI app that runs on the same computer. You need [uv](https://docs.astral.sh/uv/) and
this repository.

**Claude Code:** in this folder, run

```bash
claude mcp add --scope user konzum -- uv run --directory "$PWD" python server.py
```

**Claude Desktop** and other apps with a settings file for MCP servers: add this, with the full path to this folder.

```json
{
  "mcpServers": {
    "konzum": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/cepi/store-mcps/konzum", "python", "server.py"]
    }
  }
}
```

## Use it from your phone

Your phone can't reach your computer, so for that you run your own copy on the internet. First create a secret key. It's
the password your AI app sends with every request. If `.env` has an empty `KONZUM_MCP_KEY=` line, remove it, then run in
this folder:

```bash
echo "KONZUM_MCP_KEY=$(openssl rand -hex 32)" >> .env
```

Then choose where it runs.

### On your own server

**Next to CEPI:** [deploy/README.md](../../deploy/README.md#the-konzum-mcp) has the steps. Your address is then
`https://<domain>/konzum-mcp`.

**Without CEPI:** any server with Docker will do. In this folder there:

```bash
docker build -t konzum-mcp .
```

```bash
docker run -d --name konzum-mcp --restart unless-stopped --env-file .env -p 127.0.0.1:8080:8080 konzum-mcp
```

Only the server itself can reach it now. Put something in front that adds HTTPS, such as
[Caddy](https://caddyserver.com/docs/quick-starts/reverse-proxy), and passes requests on to port 8080. Your address is
then `https://<domain>/mcp`.

**More than one account:** one copy can serve several Konzum accounts. Each has its own key, and the key decides whose
cart and orders are used. Add a pair with the same ending, any word or number, to `.env`:

```bash
KONZUM_TOKEN_2=...
KONZUM_MCP_KEY_2=...
```

To take an account out, remove its pair. After a change in `.env`, start the container anew: with plain Docker, remove
it (`docker rm -f konzum-mcp`) and repeat the `docker run` above.

### On Cloudflare

Good if you have no server. It needs the **Workers Paid plan ($5 a month)** and serves one account. Normal use should
stay within what the plan includes: about 50 hours awake a month, and the server sleeps after 10 idle minutes.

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
`https://konzum-mcp.<you>.workers.dev`. Yours is that with `/mcp` at the end. The first time, give it a few minutes to
come up; later, the first request after a break takes a few seconds longer.

After a change in `.env`, run `npm run deploy` again. `npx wrangler delete` removes the server.

### Add it to your AI app

It works with apps that can send a key with their requests. In Claude, on claude.ai, open the connectors page and choose
**+ Add → Add custom connector**:

- **URL:** your address
- **Sign-in method:** API key, and paste the part of `.env` after `KONZUM_MCP_KEY=`
- **Send as:** `Authorization: Bearer`

The connector then works in the Claude phone app too. For a new key, remove the connector and add it again.

## Good to know

- It is made for private use, not as a public service. Whoever has a token can act as that Konzum account, so keep `.env`
  safe.
- It stays light on Konzum: at most 3 requests at a time and 90 a minute, for all accounts together, and it remembers recent
  results for a few minutes.
- It uses Konzum's internal interface, which isn't documented, so it can change or stop working at any time. Read the shop's
  terms before you use it.

To work on it, `uv run pytest` runs the tests. They are offline and never touch the shop.
