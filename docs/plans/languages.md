# Epic: Languages

Status: done
Branch: epic/languages

## Goal

CEPI in Croatian and in English: the app, the recipes, and what Claude is told. Someone who reads Croatian gets an app
that sounds as if it was written in Croatian, and recipes and groceries in Croatian from their Claude.

## Scope

**In:**
- The app in English and Croatian, for people with an account and for visitors, with a switch.
- A recipe says in which language it is written. The lines of a Croatian recipe read like Croatian.
- Shop sections and search work for Croatian names, also typed without č, ć, đ, š and ž.
- Claude writes recipes and new grocery names in the person's language.
- The public recipes in the reader's language come first.

**Out:**
- Translating recipes, preferences or item names, and a dictionary between "onion" and "luk".
- Links between the same recipe in two languages.
- Making recipes and photos for the public list: later, on top of this.
- More languages. Nothing stands in their way, but nothing is made ready for them either.

## Scenarios

1. A visitor whose browser prefers Croatian sees CEPI in Croatian. They sign in for the first time, their account is
   in Croatian, and the Croatian public recipes come first.
2. Someone chooses "Hrvatski" in Settings while there is unsaved text in their preferences. The app is Croatian at once,
   and the text is still there.
3. They ask Claude for a dish. Claude writes it in Croatian and saves it; its page says "Crveni luk, 2 kom, sitno
   nasjeckan", and for more servings "Češnjak, 5 češnjeva".
4. They add an English recipe to the groceries. The items stay in English, under "Voće i povrće", with "3 kom".

## Solution

- **Texts.** One catalog per language in `app/frontend/src/texts/`, without a library. The Croatian one has the type of
  the English one, so a missing text fails the build. Texts with values are functions; Croatian plurals go through
  `Intl.PluralRules`. The language is one value for the whole page (`language.ts`), so a switch changes the texts in
  place and nothing is loaded again.
- **Whose language.** `users.language` for people with an account. For visitors a cookie with what they chose, else the
  first of the browser's languages that CEPI has, else English. The sign-in link carries the language that is on the
  page, and a new account gets it. An existing account's language wins over the browser's.
- **The backend writes no texts for people.** Refusals and problems are a code with values (`refusals.py`), and the
  app writes the sentence. The English message next to the code is for Claude, whose tool errors stay English. Times are
  minutes; the app writes them out.
- **Recipes.** `recipes.language`, part of `RecipeContent` and needed for a new recipe. Item names, notes and headings are
  in that language. A line follows the recipe's language, everything around it the app's.
- **Croatian lines** say the item first and then the amount: "Brašno, 200 g". After an amount Croatian needs the genitive
  and different forms for 1, 2 and 5, which can't be made safely from a name. Only the units have such forms, and there are
  few of them. A fraction takes the genitive singular ("½ žličice"); a range goes by its upper number.
- **Sections** know Croatian names next to the English ones, in one table, because a list can have both. The noun can
  be first ("mlijeko za tijelo") or last ("crveni luk"), and adjectives come in all genders.
- **Claude** gets the person's language from `get_overview`, and the rule in its instructions.

## Constraints

- What is saved doesn't change: units, sections and meals keep their English names in the database and the API.
- Claude's instructions stay under 4,096 characters, with photos on and off.
- Croatian never inflects a name or a value that is filled in, and doesn't assume anyone's gender.
- Existing accounts and recipes are English after the migration.

## Acceptance criteria

- [x] Every text a person sees is in both catalogs; no text is left in the components.
- [x] The switch works in Settings and for visitors, without a reload and without losing what was typed.
- [x] A new account has the language of the page it signed in from.
- [x] Croatian lines are right for 1, 2, 5, 11, 21, 22 and 1½, scaled, and for ranges.
- [x] Common Croatian items are found in their section, also in the plural and without diacritics.
- [x] Searching "cesnjak" finds "češnjak" in the recipes and the suggestions.
- [x] Claude gets the language, has to set it for a new recipe, and sees it when reading and searching.
- [x] The migration runs up and down.
- [x] The main pages fit at 360 px in Croatian; English reads as before.
- [x] All tests, linters and the build pass, and `CLAUDE.md` describes the result.

## Decisions

- 2026-12-24 — Library or own catalogs → own, typed; two languages and some 400 texts don't need more.
- 2026-12-24 — "paprika" is a spice in English and a vegetable in Croatian → alone it goes by the language of whoever
  reads the list; "crvena paprika" is a vegetable and "mljevena paprika" the spice for everyone. A section that someone
  chose holds for the whole household.
- 2026-12-24 — Forms of address → "ti".

- 2026-12-24 — Invite links came to master meanwhile → their texts are in both catalogs too, and the form on a link's
  page sends the language along. The migration is 0025, after theirs.

## Open questions

- Whether each public recipe will be there in both languages.

## Tasks

### T1 — Languages

- **Status:** done
- **Depends on:** —
- **Goal:** all of the above.
- **Done when:** the acceptance criteria hold.
