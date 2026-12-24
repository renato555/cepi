# Tommy MCP

Lets Claude search [Tommy](https://www.tommy.hr/), browse sales, read your past orders and fill your
cart. It never checks out: you review the cart and pay yourself. Not affiliated with Tommy.

| Tool | Does |
|---|---|
| `search_items` | Finds products for a whole shopping list; things you bought before come first |
| `browse_sales` | Lists current deals in one category |
| `view_cart` | Shows your cart |
| `update_cart` | Sets quantities, in kg or pieces |
| `order_history` | Lists your past orders |

## Before you use it

Tommy's [terms](https://www.tommy.hr/opci-uvjeti-kupnje) say your account is accessed only through a
browser on tommy.hr or the Tommy app (2.2.9), and Tommy can close an account without warning if it
suspects a breach (5.12). This server uses your account through Tommy's API instead, so you take that
risk for your own account. Decide for yourself.

## Your token

The server acts as you, using the refresh token from your own Tommy login.

1. Log in at <https://www.tommy.hr/>.
2. Press F12 and open **Application → Cookies → https://www.tommy.hr** (in Firefox: **Storage**).
3. Copy the value of `refresh_token`.
4. Copy `.env.example` to `.env` and put it after `TOMMY_REFRESH_TOKEN=`.

Treat it like a password: it gives access to your cart, orders and profile. Don't paste it into a chat.
The server trades it for a new login every hour. How long it lasts is not known yet: if the server says
Tommy rejected it, log in again and copy a new one. Search and sales work without it.

## Your store

Prices and stock differ between stores. The server uses the store of your open cart. If you have no cart
yet, set a default store, and `update_cart` starts a pickup cart there. Find the store code:

```bash
uv run python server.py --stores split   # part of a town or store name
```

Put the code (like `prod-142-zagreb-supilova`) after `TOMMY_STORE=` in `.env`. For delivery instead of
pickup, choose your address on tommy.hr once: the server then uses that cart.

## Run and test

```bash
uv run python server.py   # the MCP server, over stdio
uv run pytest             # offline, never touches the shop
```

## Use it from your phone

Your phone can't reach a server on your computer, so you run your own copy on the internet. First put your
Tommy token in `.env`, as above, and create your secret key. It's the password Claude sends with every
request. If `.env` has an empty `TOMMY_MCP_KEY=` line, remove it first. In this folder:

```bash
echo "TOMMY_MCP_KEY=$(openssl rand -hex 32)" >> .env
```

Then choose where it runs: on your own server or on Cloudflare.

### On your own server

Any server with Docker will do. In this folder there:

```bash
docker build -t tommy-mcp .
```

```bash
docker run -d --name tommy-mcp --restart unless-stopped --env-file .env -p 127.0.0.1:8080:8080 tommy-mcp
```

Only the server itself can reach it now. Put something in front that adds HTTPS, such as
[Caddy](https://caddyserver.com/docs/quick-starts/reverse-proxy), and passes requests on to port 8080. Your
address is then `https://<domain>/mcp`. If CEPI runs there too, its web server can do that: see
[deploy/README.md](../../deploy/README.md#the-konzum-mcp).

### On Cloudflare

This needs the **Workers Paid plan ($5 a month)**. Normal use should stay within what it includes: about 50
hours awake a month, and the server sleeps after 10 idle minutes.

You need a Cloudflare account, [Node.js](https://nodejs.org) and
[Docker](https://docs.docker.com/get-started/get-docker/) (running). In this folder:

1. Subscribe to Workers Paid in the Cloudflare dashboard, then install and log in:

   ```bash
   npm install
   npx wrangler login
   ```

2. Deploy. This uploads the server, with the values from `.env` stored as encrypted secrets:

   ```bash
   npm run deploy
   ```

   It prints your address, like `https://tommy-mcp.<you>.workers.dev`; connect it with `/mcp` at the end. The
   first time, give it a few minutes to come up.

The first request after a break takes a few seconds longer while the server wakes up. After a change in `.env`,
run `npm run deploy` again. `npx wrangler delete` removes the server.

### Connect it to Claude

On claude.ai, open the connectors page and choose **+ Add → Add custom connector**:
- **URL:** your address, with `/mcp` at the end
- **Sign-in method:** API key, and paste the part of `.env` after `TOMMY_MCP_KEY=`
- **Send as:** `Authorization: Bearer`

The connector then works in the Claude phone app too. For a new key, remove the connector and add it again.

## Please keep it personal

One copy is for one Tommy account: yours. The server limits itself to 3 requests at a time and 90 a
minute and remembers recent results for a few minutes, so it stays light on Tommy. The shop's API is
internal, so it can change or stop working at any time.
