# Epic: Redesign

Status: done
Branch: epic/redesign

## Goal

CEPI works, but looks like a prototype. After this epic it looks and feels like a product people want to open: one
visual identity, a home page for visitors and for people who are signed in, and controls, menus and dialogs that are
pleasant on a phone and on a desk.

## Scope

**In:** the whole web app: identity, typefaces, colours, header and navigation, home pages, every page, control, menu,
dialog, empty and loading state. A short marketing video made from the finished design.

**Out:** what the app can do, the API, the database and the MCP. Texts change only where the design needs it.

## Solution

Three designs were made as clickable previews; the user chose **"Colour of the day"**, with the groceries next to the
plan on a wide screen, as in the design "Side by side".

- **Colour of the day.** The app takes its colour from the dish: a photo's backdrop gives a colour, a dark and a pale
  tone of the same hue (`tint.ts`, in the browser). Lightness is fixed to ranges in which text always has enough
  contrast. A day or recipe without a photo has a colour of its own and an empty plate. Buttons, the current page and
  dialogs follow the dish that is in front. Everything else is white, or near black in the dark.
- **Type:** Rethink Sans, bundled; heavy and tight for titles.
- **Navigation:** a floating bar at the top; on a phone at the bottom, under the thumb. The picture opens a menu with
  Settings and Sign out.
- **Home** (`/`): for visitors what CEPI does, with a week of sample dishes to try; signed in, **Today**: the next meal,
  what is to buy, protein or another target, something to ask Claude, and the next days. The recipes are at
  `/recipes`, where they can also be searched.
- **Meal plan:** seven panels, of which the chosen day is open; on a phone they are below each other. On a wide screen the
  groceries are beside it: choosing a day lights up what it needs, and items can be ticked there too. What a day needs
  comes from its recipes' ingredients, read by the page; the API has no new route.
- **Groceries:** each item says which days of the coming week need it, by name, not by colour alone.
- **Controls:** main actions are buttons, the rest is in a menu. Dropdowns are the browser's `select`, styled where it
  can be (`appearance: base-select`) and the browser's own elsewhere, so phones and screen readers keep working. Days
  have a calendar, item names a suggestion list. Dialogs are sheets on a phone.
- **Motion:** only answers to what the person does. None with `prefers-reduced-motion`.

The pictures on the visitors' page are generated, of made-up dishes; nobody's recipes are used.

## Acceptance criteria

1. Every page and dialog uses the new identity, in light and dark, without scrolling sideways at 360 px.
2. Everything can be used with a keyboard, with a visible focus, and keeps its name for screen readers.
3. Text has a contrast of at least 4.5 : 1.
4. Nothing is loaded from other sites, the Google picture of the person aside.
5. All tests, linters and the build pass.
6. A video of about a minute shows how CEPI is used, with motion graphics and sound.

## Tasks

| Task | Status |
|---|---|
| T1 The redesign and home pages | done |
| T2 The video | done |

## Review

- Approved by the user on 2026-12-22. T1 is only in the frontend. All its tests, the linter and the build pass.
- Measured on the main pages: no sideways scrolling at 360, 390, 820 and 1440 px, and text contrast of at least 4.5 : 1
  in light and dark. Text over photos can't be measured that way. Only Chrome was tried, not a real phone.
- Keyboard use was checked for opening a day of the plan, not page by page.
- The video is 80 seconds, slower than first planned because the user wanted more time to read. It and its sources are
  not in git; they are in `.dev/video` of the main checkout. A smaller copy (`public/art/film.mp4`, 720p) is on the
  visitors' home page, where it loads and plays only when asked. Removed from there on 2026-12-23: a new one is made
  when the app is finished.
