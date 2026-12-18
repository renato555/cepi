---
name: show-recipes
description: Start the local recipe viewer web app and open it in the browser. Runs recipe_viewer.py (a zero-dependency server that renders every recipe in recipes/ as a searchable gallery) in the background, then opens http://localhost:8000. Use this when the user wants to browse, view, or get a visual overview of all their recipes.
allowed-tools: Bash
---

# Skill: /show-recipes — Launch the Recipe Viewer

Start the bundled `recipe_viewer.py` gallery server in the background and open it in the user's default browser.

## Process

1. **Check the server isn't already running** on port 8000:
   ```bash
   curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/ 2>/dev/null
   ```
   - If this returns `200`, the server is already up — skip straight to step 3 and just re-open the browser.

2. **Start the server in the background.** It is a blocking process, so it MUST be launched with `run_in_background: true` (never in the foreground — it will hang):
   ```bash
   python3 recipe_viewer.py
   ```
   Wait ~1.5s, then confirm it is serving:
   ```bash
   sleep 1.5 && curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/
   ```
   A `200` means it's ready.

3. **Open the browser** at the gallery URL (try each until one works; ignore failures):
   ```bash
   xdg-open http://localhost:8000 >/dev/null 2>&1 || open http://localhost:8000 >/dev/null 2>&1 || true
   ```

4. **Tell the user** the viewer is running at http://localhost:8000, that recipes reload on browser refresh (no restart needed after adding/editing a recipe), and that they can stop it by killing the background process or with Ctrl+C in its terminal.

## Notes

- The server has zero dependencies (Python standard library only), so no install step is needed.
- It binds to `127.0.0.1:8000` (local only).
- If the browser doesn't pop up automatically (common on headless setups), just point the user to http://localhost:8000 to open manually.