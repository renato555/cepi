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

Treat it like a password: it gives access to your cart and orders, and we know of no sure way to revoke it.
Don't paste it into a chat. It can stop working without notice; then get a new one the same way. Search and
sales work without it.

## Run and test

```bash
uv run python server.py   # the MCP server, over stdio
uv run pytest             # offline, never touches the shop
```

## Use it from your phone

Your phone can't reach a server on your computer, so you run your own copy on the internet. First put your
Konzum token in `.env`, as above, and create your secret key. It's the password Claude sends with every
request. If `.env` has an empty `KONZUM_MCP_KEY=` line, remove it first. In this folder:

```bash
echo "KONZUM_MCP_KEY=$(openssl rand -hex 32)" >> .env
```

Then choose where it runs:

- **Your own server**, next to CEPI: see [deploy/README.md](../../deploy/README.md#the-konzum-mcp). Its address
  is `https://<domain>/konzum-mcp`. Without CEPI, run the `Dockerfile` behind anything that adds HTTPS; the
  address then ends in `/mcp`.
- **Cloudflare**: see below.

### Connect it to Claude

On claude.ai, open the connectors page and choose **+ Add → Add custom connector**:
- **URL:** your address
- **Sign-in method:** API key, and paste the part of `.env` after `KONZUM_MCP_KEY=`
- **Send as:** `Authorization: Bearer`

The connector then works in the Claude phone app too.

### More than one account

On your own server, one copy can serve several Konzum accounts. Each has its own key, and the key decides whose
cart and orders are used. Add a pair with the same ending to `.env`, and start the server again:

```bash
KONZUM_TOKEN_2=...
KONZUM_MCP_KEY_2=...
```

The ending can be any word or number. To take an account out, remove its pair.

### On Cloudflare

This needs the **Workers Paid plan ($5 a month)** and serves one account. Normal use should stay within what the
plan includes: about 50 hours awake a month, and the server sleeps after 10 idle minutes.

You need a Cloudflare account, [Node.js](https://nodejs.org) and
[Docker](https://docs.docker.com/get-started/get-docker/) (running). In this folder:

1. Subscribe to Workers Paid in the Cloudflare dashboard, then install and log in:

   ```bash
   npm install
   npx wrangler login
   ```

2. Deploy. This uploads the server, with the two values from `.env` stored as encrypted secrets:

   ```bash
   npm run deploy
   ```

   It prints your address, like `https://konzum-mcp.<you>.workers.dev`; connect it with `/mcp` at the end. The
   first time, give it a few minutes to come up.

The first request after a break takes a few seconds longer while the server wakes up.

**New token or key?** Change `.env` and run `npm run deploy` again. For a new key, also remove the
connector in Claude and add it again. **Done with it?** `npx wrangler delete` removes the server.

## Please keep it small

It is made for private use, not as a public service. Whoever has a token can act as that Konzum account, so keep
`.env` safe. The server limits itself to 3 requests at a time and 90 a minute, for all accounts together, and
remembers recent results for a few minutes, so it stays light on Konzum. The shop's API is
internal, so it can change or stop working at any time.
