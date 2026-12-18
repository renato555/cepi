# Konzum MCP

Lets Claude search [Konzum](https://www.konzum.hr/web/), browse sales, read your past orders and fill
your cart. It never checks out: you review the cart and pay yourself. Not affiliated with Konzum.

| Tool | Does |
|---|---|
| `search_items` | Finds products for a whole shopping list; things you bought before come first |
| `browse_sales` | Lists current deals, by category |
| `view_cart` | Shows your cart |
| `update_cart` | Sets quantities, in kg or pieces |
| `order_history` | Lists your past orders |

## Your token

The server acts as you, using a token from your own Konzum account.

1. Log in at <https://www.konzum.hr/web/>.
2. View the page source and search for `Spree.api_key`. The token is the text in quotes.
3. Copy `.env.example` to `.env` and put it after `KONZUM_TOKEN=`.

Treat it like a password: it gives access to your cart and orders, seems to last for months, and we know
of no way to revoke it. Don't paste it into a chat. Search and sales work without it.

## Run and test

```bash
uv run python server.py   # started for you by .mcp.json in the repo root
uv run pytest             # offline, never touches the shop
```

## Use it from your phone

Your phone can't reach a server on your computer, so you run your own copy on Cloudflare. This needs the
**Workers Paid plan ($5 a month)**. Normal use should stay within what it includes: about 50 hours awake
a month, and the server sleeps after 10 idle minutes.

You need a Cloudflare account, [Node.js](https://nodejs.org), [Docker](https://docs.docker.com/get-started/get-docker/)
(running), and `KONZUM_TOKEN` in `.env` from above. In this folder:

1. Create your secret key. It's the password Claude sends with every request:

   ```bash
   echo "KONZUM_MCP_KEY=$(openssl rand -hex 32)" >> .env
   ```

2. Subscribe to Workers Paid in the Cloudflare dashboard, then install and log in:

   ```bash
   npm install
   npx wrangler login
   ```

3. Deploy. This uploads the server, with the two values from `.env` stored as encrypted secrets:

   ```bash
   npm run deploy
   ```

   It prints your address, like `https://konzum-mcp.<you>.workers.dev`. The first time, give it a few
   minutes to come up.

4. On claude.ai, open the connectors page and choose **+ Add → Add custom connector**:
   - **URL:** your address with `/mcp` at the end
   - **Sign-in method:** API key, and paste the part of `.env` after `KONZUM_MCP_KEY=`
   - **Send as:** `Authorization: Bearer`

The connector then works in the Claude phone app too. The first request after a break takes a few seconds
longer while the server wakes up.

**New token or key?** Change `.env` and run `npm run deploy` again. For a new key, also remove the
connector in Claude and add it again. **Done with it?** `npx wrangler delete` removes the server.

## Please keep it personal

One copy is for one Konzum account: yours. The server limits itself to 3 requests at a time and 90 a
minute and remembers recent results for a few minutes, so it stays light on Konzum. The shop's API is
internal, so it can change or stop working at any time.
