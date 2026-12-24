# CEPI

**Decide what to cook, and have the groceries on your list.**

CEPI remembers your recipes, what you like to eat and what you usually buy, and gives all of it to your AI assistant. Tell
your assistant what you feel like. It suggests something that suits you, and what you need for it goes on one list that you
take to the shop.

![CEPI's home page: "Cook what you like", next to a pan of shakshuka](docs/images/home.webp)

**It's at [mycepi.com](https://mycepi.com)**, in English and Croatian, on a phone and on a computer. CEPI is by invitation:
ask someone who uses it for a link.

## What you can say to your assistant

CEPI works with AI apps that support [MCP](https://modelcontextprotocol.io), such as Claude and ChatGPT. Connect it once,
then just talk:

- *"What can I cook tonight in 20 minutes, with a lot of protein?"*
- *"Save this recipe to CEPI."*
- *"Show me some public recipes with fish."*
- *"We're making the curry on Friday. Put what we need on the list."*
- *"Remember that I don't like olives."*
- *"Let's go through the groceries before I order."*

In apps that can show it, recipes appear in the conversation as cards with photos, and the groceries as a checklist: untick
what you have at home, tick what you're out of, save.

<img src="docs/images/checklist.webp" width="560" alt="The grocery checklist in a conversation: what the recipes need, and what is usual">

## What CEPI does

**Recipes.** Your assistant writes them all down the same way, so they are easy to find and to follow. Search them, or
filter by meal, time, calories and protein. Change the number of servings and the amounts follow. Correct a recipe
yourself, add a photo or have one generated, and share it with a link.

**Public recipes.** More than 130 dishes to get ideas from. Save a copy of one and it's yours to change.

**Groceries.** One list, sorted by the sections of a shop, that you can tick off even without a signal. Add a recipe and
untick what you have at home; CEPI remembers that for the next time. What you always want to have, such as milk or coffee,
is one tap away.

**Preferences.** A short text about what you like, what you can't eat and how you cook. Your assistant reads it before it
suggests anything, and you can read and correct every word.

**Household.** People who cook together see each other's recipes and share one grocery list, and everyone's assistant knows
what the others like.

There is no meal plan and no food log, on purpose: you decide what to eat when you feel like it. Calories and protein are
estimates, not measurements.

## Get started

1. Open your invite link and sign in with Google.
2. Click your name to open Settings. It shows CEPI's address for AI apps, with links to how ChatGPT, Claude and Claude Code
   add it.
3. Ask your assistant for something to cook.

If something new doesn't show up in your AI app, disconnect CEPI there, connect it again and start a new chat.

## Fill the cart too

Two extra tools let your assistant look up what's on your list in a Croatian supermarket, compare prices and fill your cart.
You always check and pay for the order yourself.

- [Konzum](store-mcps/konzum/README.md)
- [Tommy](store-mcps/tommy/README.md)

They are separate from CEPI, and you run them yourself with your own account. They aren't affiliated with the shops.

## Run your own

CEPI is open source, so you can also run it yourself: [on a server](deploy/README.md), or
[on your computer](docs/development.md) to try it or change it.

## License

[MIT](LICENSE)
