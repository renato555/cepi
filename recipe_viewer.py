#!/usr/bin/env python3
"""
CEPI Recipe Viewer — a tiny zero-dependency web app that gives a visual
overview of every recipe in the recipes/ folder.

Run it:
    python3 recipe_viewer.py
then open http://localhost:8000 in your browser.

It reads each recipes/<name>/recipe.json (and the folder's image, whatever it
is called) and renders a searchable gallery. Click a card for the full recipe.
"""

import html
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
RECIPES_DIR = ROOT / "recipes"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
PORT = 8000


def load_recipes():
    """Return a sorted list of recipe dicts, one per valid folder."""
    recipes = []
    if not RECIPES_DIR.is_dir():
        return recipes
    for folder in sorted(RECIPES_DIR.iterdir()):
        recipe_file = folder / "recipe.json"
        if not folder.is_dir() or not recipe_file.is_file():
            continue
        try:
            data = json.loads(recipe_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        # Find the first image file in the folder, whatever it's named.
        image = None
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() in IMAGE_EXTS:
                image = f.name
                break
        data["_slug"] = folder.name
        data["_image"] = image
        recipes.append(data)
    return recipes


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --bg: #faf7f2; --card: #ffffff; --ink: #2c2622; --muted: #8a7f75;
    --accent: #c0562f; --accent-soft: #f6e7de; --line: #ece5db;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    line-height: 1.55;
  }}
  a {{ color: inherit; text-decoration: none; }}
  header.top {{
    padding: 32px 24px 20px; text-align: center;
    border-bottom: 1px solid var(--line); background: var(--card);
  }}
  header.top h1 {{ margin: 0; font-size: 30px; letter-spacing: -0.5px; }}
  header.top h1 span {{ color: var(--accent); }}
  header.top p {{ margin: 6px 0 0; color: var(--muted); }}
  .wrap {{ max-width: 1600px; margin: 0 auto; padding: 24px; }}
  #search {{
    width: 100%; max-width: 480px; margin: 18px auto 0; display: block;
    padding: 12px 16px; font-size: 15px; border: 1px solid var(--line);
    border-radius: 999px; background: var(--bg); outline: none;
  }}
  #search:focus {{ border-color: var(--accent); }}
  .grid {{
    display: grid; gap: 20px;
    grid-template-columns: repeat(5, 1fr);
  }}
  @media (max-width: 1300px) {{ .grid {{ grid-template-columns: repeat(4, 1fr); }} }}
  @media (max-width: 1050px) {{ .grid {{ grid-template-columns: repeat(3, 1fr); }} }}
  @media (max-width: 780px)  {{ .grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  @media (max-width: 520px)  {{ .grid {{ grid-template-columns: 1fr; }} }}
  .card {{
    background: var(--card); border: 1px solid var(--line); border-radius: 14px;
    overflow: hidden; display: flex; flex-direction: column;
    transition: transform .12s ease, box-shadow .12s ease;
  }}
  .card:hover {{ transform: translateY(-3px); box-shadow: 0 10px 24px rgba(0,0,0,.08); }}
  .thumb {{ aspect-ratio: 4/3; background: var(--accent-soft); overflow: hidden; }}
  .thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .thumb.empty {{ display: flex; align-items: center; justify-content: center;
    color: var(--accent); font-size: 40px; }}
  .card .body {{ padding: 14px 16px 16px; display: flex; flex-direction: column; flex: 1; }}
  .card h3 {{ margin: 0 0 6px; font-size: 17px; }}
  .card .desc {{ margin: 0; color: var(--muted); font-size: 13.5px;
    display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
  .meta {{ margin-top: 12px; display: flex; gap: 14px; font-size: 12.5px; color: var(--muted); }}
  .tags {{ margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; }}
  .tag {{ background: var(--accent-soft); color: var(--accent); font-size: 11px;
    padding: 3px 9px; border-radius: 999px; }}
  .empty-state {{ text-align: center; color: var(--muted); padding: 60px 0; }}

  /* Detail page */
  .back {{ display: inline-block; margin-bottom: 18px; color: var(--accent); font-weight: 600; }}
  .detail-hero {{ display: grid; grid-template-columns: 1fr 1fr; gap: 28px; align-items: start; }}
  .detail-hero img {{ width: 100%; border-radius: 14px; border: 1px solid var(--line); }}
  .detail-hero .noimg {{ aspect-ratio: 4/3; border-radius: 14px; background: var(--accent-soft);
    display: flex; align-items: center; justify-content: center; font-size: 60px; color: var(--accent); }}
  .detail h1 {{ margin: 0 0 8px; font-size: 30px; letter-spacing: -0.5px; }}
  .detail .lead {{ color: var(--muted); font-size: 16px; margin: 0 0 16px; }}
  .facts {{ display: flex; flex-wrap: wrap; gap: 10px 22px; margin: 16px 0; padding: 14px 0;
    border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); font-size: 14px; }}
  .facts b {{ display: block; color: var(--muted); font-weight: 600; font-size: 12px;
    text-transform: uppercase; letter-spacing: .5px; }}
  .cols {{ display: grid; grid-template-columns: 1fr 1.4fr; gap: 36px; margin-top: 28px; }}
  .cols h2 {{ font-size: 18px; margin: 0 0 12px; padding-bottom: 8px; border-bottom: 2px solid var(--accent-soft); }}
  .ingredients h4 {{ margin: 16px 0 6px; font-size: 13px; text-transform: uppercase;
    letter-spacing: .5px; color: var(--accent); }}
  .ingredients ul {{ margin: 0; padding-left: 18px; }}
  .ingredients li {{ margin-bottom: 5px; }}
  .instructions ol {{ margin: 0; padding-left: 22px; }}
  .instructions li {{ margin-bottom: 12px; }}
  .notes {{ margin-top: 28px; background: var(--accent-soft); border-radius: 12px; padding: 16px 20px; }}
  .notes h2 {{ border: 0; margin-top: 0; }}
  .notes ul {{ margin: 0; padding-left: 18px; }}
  @media (max-width: 720px) {{
    .detail-hero, .cols {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
{content}
</body>
</html>"""


def esc(s):
    return html.escape(str(s), quote=True)


def render_gallery(recipes):
    cards = []
    for r in recipes:
        slug = r["_slug"]
        title = esc(r.get("title", slug))
        desc = esc(r.get("description", ""))
        tags = r.get("tags", []) or []
        # Data string used for client-side search (title + desc + tags).
        haystack = esc(" ".join([r.get("title", ""), r.get("description", "")] + tags).lower())

        if r["_image"]:
            thumb = f'<div class="thumb"><img loading="lazy" src="/img/{esc(slug)}/{esc(r["_image"])}" alt="{title}"></div>'
        else:
            thumb = '<div class="thumb empty">🍽️</div>'

        meta = []
        if r.get("prep_time"):
            meta.append(f'<span>⏱️ prep {esc(r["prep_time"])}</span>')
        if r.get("cook_time"):
            meta.append(f'<span>🔥 cook {esc(r["cook_time"])}</span>')
        if r.get("servings"):
            meta.append(f'<span>🍴 {esc(r["servings"])}</span>')

        tag_html = "".join(f'<span class="tag">{esc(t)}</span>' for t in tags[:5])

        cards.append(f"""
        <a class="card" href="/recipe/{esc(slug)}" data-search="{haystack}">
          {thumb}
          <div class="body">
            <h3>{title}</h3>
            <p class="desc">{desc}</p>
            <div class="meta">{''.join(meta)}</div>
            <div class="tags">{tag_html}</div>
          </div>
        </a>""")

    content = f"""
    <header class="top">
      <h1>CE<span>PI</span> · Recipe Collection</h1>
      <p>{len(recipes)} recipe{'s' if len(recipes) != 1 else ''} on your shelf</p>
      <input id="search" type="search" placeholder="Search by name, ingredient or tag…" autocomplete="off">
    </header>
    <div class="wrap">
      <div class="grid" id="grid">{''.join(cards)}</div>
      <div class="empty-state" id="noresults" style="display:none">No recipes match your search.</div>
    </div>
    <script>
      const search = document.getElementById('search');
      const cards = [...document.querySelectorAll('.card')];
      const noResults = document.getElementById('noresults');
      search.addEventListener('input', () => {{
        const q = search.value.trim().toLowerCase();
        let visible = 0;
        cards.forEach(c => {{
          const match = c.dataset.search.includes(q);
          c.style.display = match ? '' : 'none';
          if (match) visible++;
        }});
        noResults.style.display = visible ? 'none' : 'block';
      }});
    </script>"""
    return PAGE.format(title="CEPI · Recipes", content=content)


def render_ingredients(ingredients):
    """Handle both flat string lists and grouped {group, items} objects."""
    blocks = []
    flat = []
    for item in ingredients:
        if isinstance(item, dict) and "items" in item:
            if flat:
                blocks.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in flat) + "</ul>")
                flat = []
            lis = "".join(f"<li>{esc(i)}</li>" for i in item["items"])
            blocks.append(f'<h4>{esc(item.get("group", ""))}</h4><ul>{lis}</ul>')
        else:
            flat.append(item)
    if flat:
        blocks.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in flat) + "</ul>")
    return "".join(blocks)


def render_detail(recipe):
    r = recipe
    slug = r["_slug"]
    if r["_image"]:
        hero = f'<img src="/img/{esc(slug)}/{esc(r["_image"])}" alt="{esc(r.get("title", ""))}">'
    else:
        hero = '<div class="noimg">🍽️</div>'

    facts = []
    for label, key in [("Servings", "servings"), ("Prep", "prep_time"), ("Cook", "cook_time")]:
        if r.get(key):
            facts.append(f"<div><b>{label}</b>{esc(r[key])}</div>")
    facts_html = f'<div class="facts">{"".join(facts)}</div>' if facts else ""

    tags = r.get("tags", []) or []
    tag_html = "".join(f'<span class="tag">{esc(t)}</span>' for t in tags)
    tag_block = f'<div class="tags">{tag_html}</div>' if tags else ""

    steps = "".join(f"<li>{esc(s)}</li>" for s in r.get("instructions", []))

    notes = r.get("notes") or []
    notes_html = ""
    if notes:
        note_items = "".join(f"<li>{esc(n)}</li>" for n in notes)
        notes_html = f'<div class="notes"><h2>Notes</h2><ul>{note_items}</ul></div>'

    content = f"""
    <div class="wrap detail">
      <a class="back" href="/">← All recipes</a>
      <div class="detail-hero">
        <div>{hero}</div>
        <div>
          <h1>{esc(r.get("title", slug))}</h1>
          <p class="lead">{esc(r.get("description", ""))}</p>
          {tag_block}
          {facts_html}
        </div>
      </div>
      <div class="cols">
        <div class="ingredients">
          <h2>Ingredients</h2>
          {render_ingredients(r.get("ingredients", []))}
        </div>
        <div class="instructions">
          <h2>Instructions</h2>
          <ol>{steps}</ol>
        </div>
      </div>
      {notes_html}
    </div>"""
    return PAGE.format(title=f'{esc(r.get("title", "Recipe"))} · CEPI', content=content)


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def _send(self, body, status=200, content_type="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(self.path.split("?", 1)[0])

        if path == "/":
            self._send(render_gallery(load_recipes()))
            return

        m = re.fullmatch(r"/recipe/([^/]+)", path)
        if m:
            slug = m.group(1)
            for r in load_recipes():
                if r["_slug"] == slug:
                    self._send(render_detail(r))
                    return
            self._send(PAGE.format(title="Not found",
                       content='<div class="wrap"><a class="back" href="/">← All recipes</a>'
                               '<h1>Recipe not found</h1></div>'), status=404)
            return

        m = re.fullmatch(r"/img/([^/]+)/([^/]+)", path)
        if m:
            self._serve_image(m.group(1), m.group(2))
            return

        self._send("Not found", status=404, content_type="text/plain")

    def _serve_image(self, slug, name):
        # Resolve safely and confine to the recipe folder.
        folder = (RECIPES_DIR / slug).resolve()
        target = (folder / name).resolve()
        if RECIPES_DIR.resolve() not in target.parents or not target.is_file():
            self._send("Not found", status=404, content_type="text/plain")
            return
        ctypes = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                  ".webp": "image/webp", ".gif": "image/gif"}
        self._send(target.read_bytes(), content_type=ctypes.get(target.suffix.lower(), "application/octet-stream"))

    def log_message(self, *args):
        pass  # keep the console quiet


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    count = len(load_recipes())
    print(f"CEPI Recipe Viewer — {count} recipes loaded")
    print(f"Open http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBye!")
        server.shutdown()


if __name__ == "__main__":
    main()