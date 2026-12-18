#!/usr/bin/env python3
"""
recipe_to_html.py — Generate a beautiful single-page HTML recipe viewer.

Usage:
    python recipe_to_html.py <recipe.json> <image.(jpg|png|webp)> [output.html]

If output path is omitted, the HTML is written next to the recipe JSON file
with the same stem (e.g. recipe.html).
"""

import json
import sys
import base64
import mimetypes
from pathlib import Path


# ── helpers ──────────────────────────────────────────────────────────────────

def load_recipe(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def image_to_data_uri(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if mime is None:
        mime = "image/jpeg"
    data = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{data}"


def render_ingredient(item) -> str:
    """Render one ingredient entry (string or group object)."""
    if isinstance(item, str):
        return f'<li class="ingredient-item">{item}</li>'
    # group
    group_title = item.get("group", "")
    sub_items = "".join(
        f'<li class="ingredient-item">{i}</li>' for i in item.get("items", [])
    )
    return f'<li class="ingredient-group"><span class="group-label">{group_title}</span><ul class="ingredient-sublist">{sub_items}</ul></li>'


def render_tags(tags: list) -> str:
    return "".join(f'<span class="tag">{t}</span>' for t in tags)


def render_instructions(steps: list) -> str:
    items = []
    for i, step in enumerate(steps, 1):
        items.append(
            f"""<div class="step" style="--i:{i}">
                  <span class="step-num">{i:02d}</span>
                  <p class="step-text">{step}</p>
               </div>"""
        )
    return "\n".join(items)


def render_notes(notes: list) -> str:
    if not notes:
        return ""
    items = "".join(f'<li class="note-item">{n}</li>' for n in notes)
    return f"""
    <section class="notes-section">
      <h3 class="section-label">Notes</h3>
      <ul class="notes-list">{items}</ul>
    </section>"""


# ── HTML template ─────────────────────────────────────────────────────────────

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;1,400&family=DM+Sans:wght@300;400;500&family=DM+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

:root {{
  --cream:     #f5f0e8;
  --parchment: #ede6d6;
  --ink:       #1a1612;
  --rust:      #b84a2a;
  --sage:      #5c7a5a;
  --gold:      #c9923a;
  --muted:     #7a6e62;
  --border:    #d6cfc0;
  --left-w: 38vw;
  font-size: 16px;
}}

html, body {{
  width: 100%; height: 100%;
  background: var(--cream);
  color: var(--ink);
  font-family: 'DM Sans', sans-serif;
  overflow: hidden;
}}

.page {{
  display: grid;
  grid-template-columns: var(--left-w) 1fr;
  grid-template-rows: 42vh 1fr;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
}}

.panel-image {{
  grid-column: 1; grid-row: 1;
  position: relative; overflow: hidden;
  border-right: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
}}

.dish-image {{
  width: 100%; height: 100%;
  object-fit: cover; object-position: center center; display: block;
  filter: saturate(1.1) contrast(1.04);
}}

.image-overlay {{
  position: absolute; inset: 0;
  background: linear-gradient(to bottom, transparent 45%, rgba(26,22,18,0.45) 72%, rgba(26,22,18,0.85) 100%);
}}

.image-footer {{
  position: absolute; bottom: 0; left: 0; right: 0;
  padding: 1.25rem 1.5rem 1.1rem;
}}

.tags {{ display: flex; flex-wrap: wrap; gap: 0.35rem; margin-bottom: 0.75rem; }}

.tag {{
  font-family: 'DM Mono', monospace;
  font-size: 0.6rem; letter-spacing: 0.09em; text-transform: uppercase;
  background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.32);
  color: #fff; border-radius: 2px; padding: 0.22em 0.55em;
  backdrop-filter: blur(4px);
}}

.meta-grid {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0.4rem; }}

.meta-item {{
  background: rgba(255,255,255,0.11); border: 1px solid rgba(255,255,255,0.18);
  backdrop-filter: blur(6px); border-radius: 4px;
  padding: 0.5rem 0.4rem; text-align: center; color: #fff;
}}

.meta-label {{
  display: block; font-family: 'DM Mono', monospace;
  font-size: 0.5rem; letter-spacing: 0.13em; text-transform: uppercase;
  opacity: 0.7; margin-bottom: 0.2rem;
}}

.meta-value {{ font-weight: 500; font-size: 0.78rem; }}

.panel-ingredients {{
  grid-column: 1; grid-row: 2;
  background: var(--parchment);
  border-right: 1px solid var(--border);
  display: flex; flex-direction: column; overflow: hidden;
}}

.panel-header {{
  padding: 1.25rem 1.5rem 1rem;
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}}

.accent-line {{
  width: 2rem; height: 2px;
  background: var(--rust); margin-bottom: 0.6rem;
}}

.recipe-title {{
  font-family: 'Playfair Display', serif;
  font-size: clamp(1.2rem, 2vw, 1.75rem);
  line-height: 1.2; color: var(--ink); margin-bottom: 0.45rem;
}}

.recipe-description {{
  font-size: 0.83rem; line-height: 1.6;
  color: var(--muted); font-style: italic;
}}

.section-label {{
  font-family: 'DM Mono', monospace;
  font-size: 0.57rem; letter-spacing: 0.18em; text-transform: uppercase;
  color: var(--rust); margin-bottom: 0.9rem;
  display: flex; align-items: center; gap: 0.7rem;
}}
.section-label::after {{
  content: ''; flex: 1; height: 1px; background: var(--border);
}}

.ingredients-scroll {{
  flex: 1; overflow-y: auto; padding: 1.1rem 1.5rem;
  scrollbar-width: thin; scrollbar-color: var(--border) transparent;
}}

.ingredient-list {{ list-style: none; display: flex; flex-direction: column; }}

.ingredient-item {{
  display: flex; align-items: baseline; gap: 0.65rem;
  padding: 0.48rem 0; border-bottom: 1px solid rgba(214,207,192,0.55);
  font-size: 0.86rem; line-height: 1.4; cursor: pointer;
  transition: color 0.15s; user-select: none;
}}
.ingredient-item::before {{
  content: ''; display: inline-block;
  width: 5px; height: 5px; border-radius: 50%;
  background: var(--rust); flex-shrink: 0;
  margin-top: 0.45em; transition: transform 0.15s;
}}
.ingredient-item:hover {{ color: var(--rust); }}
.ingredient-item:hover::before {{ transform: scale(1.5); }}
.ingredient-item.checked {{ text-decoration: line-through; color: var(--muted); opacity: 0.55; }}
.ingredient-item.checked::before {{ background: var(--sage); }}

.ingredient-group {{ list-style: none; margin-top: 0.9rem; }}
.group-label {{
  display: block; font-family: 'Playfair Display', serif;
  font-style: italic; font-size: 0.82rem;
  color: var(--gold); margin-bottom: 0.35rem;
}}
.ingredient-sublist {{
  list-style: none; padding-left: 0.5rem;
  border-left: 2px solid var(--border);
}}

.notes-section {{
  padding: 1.25rem 2rem 2rem;
  border-top: 1px solid var(--border);
  margin-top: 0.5rem;
}}
.notes-list {{ list-style: none; display: flex; flex-direction: column; gap: 0.45rem; }}
.note-item {{
  font-size: 0.75rem; line-height: 1.55; color: var(--muted);
  padding-left: 1rem; position: relative;
}}
.note-item::before {{
  content: '\2605'; position: absolute; left: 0;
  color: var(--gold); font-size: 0.52rem; top: 0.3em;
  font-family: serif;
}}

.panel-instructions {{
  grid-column: 2; grid-row: 1 / 3;
  display: flex; flex-direction: column; overflow: hidden;
  background: var(--cream);
}}

.instructions-header {{
  padding: 1.75rem 2rem 1.1rem; border-bottom: 1px solid var(--border);
  flex-shrink: 0; display: flex; align-items: center; justify-content: space-between;
}}

.progress-bar-wrap {{ height: 3px; background: var(--border); flex-shrink: 0; }}
.progress-bar {{
  height: 100%; background: linear-gradient(90deg, var(--rust), var(--gold));
  width: 0%; transition: width 0.3s ease;
}}

.instructions-scroll {{
  flex: 1; overflow-y: auto; padding: 1.25rem 2rem 2rem;
  scrollbar-width: thin; scrollbar-color: var(--border) transparent;
}}

.steps {{ display: flex; flex-direction: column; }}

.step {{
  display: grid; grid-template-columns: 2.4rem 1fr; gap: 1rem;
  padding: 1.1rem 0.25rem; border-bottom: 1px solid rgba(214,207,192,0.5);
  animation: fadeUp 0.45s ease both; animation-delay: calc(var(--i) * 0.05s);
  cursor: pointer; border-radius: 4px; transition: background 0.15s;
}}
.step:hover {{ background: rgba(184,74,42,0.04); }}
.step.done {{ opacity: 0.4; }}
.step.done .step-num {{ background: var(--sage); }}
.step.done .step-text {{ text-decoration: line-through; color: var(--muted); }}

.step-num {{
  width: 2.1rem; height: 2.1rem; border-radius: 50%;
  background: var(--rust); color: #fff;
  font-family: 'DM Mono', monospace; font-size: 0.7rem;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; margin-top: 0.15rem;
  transition: background 0.2s; letter-spacing: 0.02em;
}}

.step-text {{
  font-size: 0.88rem; line-height: 1.75; color: var(--ink);
  transition: text-decoration 0.15s, color 0.15s;
}}

@keyframes fadeUp {{
  from {{ opacity: 0; transform: translateY(8px); }}
  to   {{ opacity: 1; transform: translateY(0); }}
}}

@media (max-width: 860px) {{
  html, body {{ overflow: auto; }}
  .page {{ display: block; height: auto; overflow: visible; }}
  .panel-image {{ height: 56vw; min-height: 220px; max-height: 380px; border-right: none; }}
  .panel-ingredients, .panel-instructions {{ overflow: visible; height: auto; border-right: none; }}
  .ingredients-scroll, .instructions-scroll {{ overflow: visible; height: auto; }}
  .recipe-title {{ font-size: 1.4rem; }}
}}
</style>
</head>
<body>

<div class="page">

  <aside class="panel-image"{no_image_style}>
    <img class="dish-image" src="{image_uri}" alt="{title}"{hidden_img}>
    <div class="image-overlay"></div>
    <div class="image-footer">
      <div class="tags">{tags_html}</div>
      <div class="meta-grid">
        <div class="meta-item">
          <span class="meta-label">Prep</span>
          <span class="meta-value">{prep_time}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Cook</span>
          <span class="meta-value">{cook_time}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">Serves</span>
          <span class="meta-value">{servings}</span>
        </div>
      </div>
    </div>
  </aside>

  <section class="panel-ingredients">
    <div class="panel-header">
      <div class="accent-line"></div>
      <h1 class="recipe-title">{title}</h1>
      <p class="recipe-description">{description}</p>
    </div>
    <div class="ingredients-scroll">
      <h3 class="section-label">Ingredients</h3>
      <ul class="ingredient-list" id="ingredient-list">
        {ingredients_html}
      </ul>
    </div>
  </section>

  <section class="panel-instructions">
    <div class="instructions-header">
      <h3 class="section-label" style="margin-bottom:0">Method</h3>
      <span id="step-counter" style="font-family:'DM Mono',monospace;font-size:0.63rem;color:var(--muted);letter-spacing:0.08em"></span>
    </div>
    <div class="progress-bar-wrap">
      <div class="progress-bar" id="progress-bar"></div>
    </div>
    <div class="instructions-scroll">
      <div class="steps" id="steps">
        {instructions_html}
      </div>
      {notes_html}
    </div>
  </section>

</div>

<script>
document.querySelectorAll('.ingredient-item').forEach(el => {{
  el.addEventListener('click', () => el.classList.toggle('checked'));
}});

const steps = document.querySelectorAll('.step');
const bar = document.getElementById('progress-bar');
const counter = document.getElementById('step-counter');
const total = steps.length;

function updateProgress() {{
  const done = document.querySelectorAll('.step.done').length;
  bar.style.width = total ? (done / total * 100) + '%' : '0%';
  counter.textContent = done + '\u202f/\u202f' + total + ' done';
}}

steps.forEach(el => {{
  el.addEventListener('click', () => {{
    el.classList.toggle('done');
    updateProgress();
  }});
}});

updateProgress();
</script>

</body>
</html>
"""



# ── main ──────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    recipe_path = Path(sys.argv[1])

    # Detect if second arg is an image or an output path
    image_path  = None
    output_path = recipe_path.with_suffix(".html")
    for arg in sys.argv[2:]:
        p = Path(arg)
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            image_path = p
        elif p.suffix.lower() == ".html":
            output_path = p

    recipe = load_recipe(recipe_path)
    image_uri = image_to_data_uri(image_path) if image_path else ""

    html = HTML_TEMPLATE.format(
        title            = recipe["title"],
        description      = recipe.get("description", ""),
        servings         = recipe.get("servings", "—"),
        prep_time        = recipe.get("prep_time", "—"),
        cook_time        = recipe.get("cook_time", "—"),
        tags_html        = render_tags(recipe.get("tags", [])),
        ingredients_html = "\n".join(render_ingredient(i) for i in recipe.get("ingredients", [])),
        instructions_html= render_instructions(recipe.get("instructions", [])),
        notes_html       = render_notes(recipe.get("notes", [])),
        image_uri        = image_uri,
        no_image_style   = ' style="background:var(--parchment)"' if not image_path else "",
        hidden_img       = ' style="display:none"' if not image_path else "",
    )

    output_path.write_text(html, encoding="utf-8")
    print(f"✓ Recipe page written to: {output_path}")


if __name__ == "__main__":
    main()