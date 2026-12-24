import type { ReactNode } from 'react'
import type { MealLabel, Nutrient, Section } from '../api'

/** Makes a link, a button or bold text of a part of a sentence. */
type Wrap = (text: string) => ReactNode
/** What the API says about a refusal or a problem with a field. */
type Values = Record<string, unknown>
/** What a recipe may lack, so that a filter can't say whether it fits. */
type Lacking = 'meals' | 'nutrition'

const LIST = new Intl.ListFormat('en-GB', { type: 'conjunction' })
const DAY = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long' })
const DATE = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium' })
const DATE_TIME = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' })
const shortDate = (date: string) => DATE.format(new Date(date))
const WHOLE = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 })
const ONE_DECIMAL = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 })

const UNIT_PLURALS: Record<string, string> = {
  cup: 'cups',
  clove: 'cloves',
  can: 'cans',
  sheet: 'sheets',
  handful: 'handfuls',
  pinch: 'pinches',
  bunch: 'bunches',
  piece: 'pieces',
}

/** "2027-01-01" → "1 January". */
const day = (iso: unknown) => DAY.format(new Date(`${iso}T00:00:00`))

const servings = (n: number) => `${n} ${n === 1 ? 'serving' : 'servings'}`
const lacks: Record<Lacking, string> = { meals: 'meals', nutrition: 'nutrition' }
const meals: Record<MealLabel, string> = { breakfast: 'Breakfast', lunch: 'Lunch', dinner: 'Dinner', snack: 'Snack' }
const nutrients: Record<Nutrient, string> = { calories: 'Calories', protein: 'Protein', carbs: 'Carbs', fat: 'Fat' }

const sections: Record<Section, string> = {
  produce: 'Fruit and vegetables',
  'meat and fish': 'Meat and fish',
  'dairy and eggs': 'Dairy and eggs',
  bakery: 'Bakery',
  'pasta, rice and baking': 'Pasta, rice and baking',
  'tins and jars': 'Tins and jars',
  'oils, sauces and spices': 'Oils, sauces and spices',
  'snacks and sweets': 'Snacks and sweets',
  drinks: 'Drinks',
  frozen: 'Frozen',
  household: 'Household',
  'personal care': 'Personal care',
  'baby and pets': 'Baby and pets',
  other: 'Other',
}
const shortSections: Record<Section, string> = {
  produce: 'Fruit & veg',
  'meat and fish': 'Meat & fish',
  'dairy and eggs': 'Dairy & eggs',
  bakery: 'Bakery',
  'pasta, rice and baking': 'Pasta & baking',
  'tins and jars': 'Tins & jars',
  'oils, sauces and spices': 'Oils & spices',
  'snacks and sweets': 'Snacks',
  drinks: 'Drinks',
  frozen: 'Frozen',
  household: 'Household',
  'personal care': 'Personal care',
  'baby and pets': 'Baby & pets',
  other: 'Other',
}

const goneOrClosed = "This recipe is gone, or you can't read it any more."

export const en = {
  // --- used in many places ---
  list: (names: string[]) => LIST.format(names),
  /** To read: only small numbers of grams have a decimal. */
  number: (value: number, decimal: boolean) => (decimal ? ONE_DECIMAL : WHOLE).format(value),
  minutes(total: number): string {
    const hours = Math.floor(total / 60)
    const rest = total % 60
    if (hours && rest) return `${hours} hr ${rest} min`
    return hours ? `${hours} hr` : `${rest} min`
  },
  /** The unit's name after this amount. */
  unit: (unit: string, amount: number): string => (amount > 1 && UNIT_PLURALS[unit]) || unit,
  meals,
  sections,
  shortSections,
  nutrients,
  /** After its number: "43 g protein". */
  nutrientAmount: (nutrient: Nutrient, number: string) =>
    nutrient === 'calories' ? `${number} kcal` : `${number} g ${nutrients[nutrient].toLowerCase()}`,
  optional: '(optional)',
  loading: 'Loading…',
  loadingRecipe: 'Loading the recipe…',
  loadingRecipes: 'Loading the recipes…',
  back: 'Back',
  cancel: 'Cancel',
  done: 'Done',
  edit: 'Edit',
  remove: 'Remove',
  save: 'Save',
  saving: 'Saving…',
  notNow: 'Not now',
  amount: 'Amount',
  unitLabel: 'Unit',
  recipeNotFound: 'Recipe not found',
  couldntLoadRecipe: (why: string) => `Couldn't load this recipe. ${why}`,
  couldntLoadRecipes: (why: string) => `Couldn't load the recipes. ${why}`,

  // --- when something doesn't work ---
  problems: {
    unreachable: "CEPI can't be reached. Check your connection and try again.",
    wentWrong: (status: number | null) =>
      status === null ? 'Something went wrong. Try again.' : `Something went wrong (the API answered ${status}). Try again.`,
    signedOut: 'You have been signed out.',
    gone: 'This is gone.',
    recipeGone: 'This recipe is gone.',
    recipeGoneOrClosed: goneOrClosed,
    invalid: 'Some of what you typed needs another look.',
    cantReach: (why: string) => `Can't open CEPI right now. ${why}`,
  },
  /** Why CEPI doesn't do something, by the backend's code (`refusals.py`). */
  refusals: {
    in_household_with_others: () => 'You are in a household with others. Leave it first, on the Groceries page, to accept this.',
    too_many_items: ({ max }: Values) =>
      `The groceries can have at most ${max} items. Nothing was changed; remove some first.`,
    item_is_gone: () => "This item can't be brought back any more. Add it again.",
    photo_too_large: ({ max_mb }: Values) => `The photo is larger than ${max_mb} MB.`,
    photo_too_many_pixels: () => 'The photo has too many pixels. Use a smaller version of it.',
    photo_wrong_type: () => "This file isn't a JPEG, PNG or WebP image.",
    photo_unreadable: () => "The photo can't be read; the file may be damaged.",
    photos_off: () => "Generating photos isn't set up in this CEPI.",
    photos_busy: () => 'CEPI is busy with other photos. Try again in a moment.',
    too_many_uploads: () => 'You have uploaded a lot of photos in a short time. Try again later.',
    has_photo: () => "This recipe already has a photo. Remove it on the recipe's edit page first.",
    photo_being_made: () => 'A photo is already being made for this recipe.',
    photos_used_up: ({ per_month, new_on }: Values) =>
      `This month's ${per_month} generated photos are used up. There are new ones from ${day(new_on)}. Uploading a photo still works.`,
  },
  /** Why a photo couldn't be made (`generation.Problem`). */
  photoProblems: {
    refused: "The image model wouldn't make this photo. A different wish may help.",
    unavailable: "The image service isn't available at the moment. Try again later.",
    failed: "The photo couldn't be made. Try again.",
    interrupted: 'Making the photo was interrupted. Try again.',
  },
  /** Why a sign-in was refused, by the code in `?auth_error=…`. */
  authErrors: {
    not_invited: "CEPI is by invitation, and this Google account has none yet. Ask someone who uses CEPI for a link.",
    unverified: "This Google account's email address isn't verified, so CEPI can't sign you in.",
    state: 'That sign-in expired or was started in another window. Please try again.',
    cancelled: 'Sign-in was cancelled.',
    google: "Signing in with Google didn't work. Please try again.",
    not_configured: "Google sign-in isn't set up in this environment yet.",
    too_many_sign_ins: 'There have been too many sign-ins from your network in a short time. Try again later.',
    conflict: 'This email address already belongs to another CEPI account.',
    other: 'Sign-in failed. Please try again.',
  },

  // --- the pages' frame ---
  pages: 'Pages',
  recipes: 'Recipes',
  groceriesPage: 'Groceries',
  settingsPage: 'Settings',
  signIn: 'Sign in',
  signOut: 'Sign out',
  pageNotFound: 'Page not found',
  goToRecipes: 'Go to your recipes',
  closeDialog: 'Close this dialog',
  suggestions: 'Suggestions',
  leave: {
    title: 'Leave without saving?',
    confirm: 'Leave',
    stay: 'Keep editing',
    text: 'What you changed will be lost.',
  },
  copy: {
    copy: 'Copy',
    copied: 'Copied',
    link: 'Copy the link',
    address: 'Copy the address',
    message: 'Copy the message',
  },

  landing: {
    title: 'Cook what you like',
    lead: 'CEPI keeps your recipes, your tastes and your groceries. Your AI assistant uses them to suggest what to eat, and puts what you need on your list.',
    signIn: 'Sign in with Google',
    feelLike: 'What do you feel like?',
    /** By the photo's name. */
    dishes: {
      lemon: { name: 'Lemon', dish: 'Lemon chicken with orzo' },
      tomato: { name: 'Tomato', dish: 'Shakshuka with feta' },
      avocado: { name: 'Avocado', dish: 'Prawn tacos with avocado' },
      orange: { name: 'Orange', dish: 'Salmon with orange and fennel' },
      pepper: { name: 'Pepper', dish: 'Stuffed peppers with mash' },
    },
    film: {
      title: 'CEPI in one minute',
      play: 'Play with music',
      /** For who can't see it. */
      label:
        'Film: someone says what they like, and their AI assistant suggests prawn tacos and saves the recipe. What it needs goes on the grocery list, next to what they always buy. They tick it off in the shop, or their assistant fills the shop’s cart, they check out and drive by to pick it up.',
    },
    recipes: {
      title: 'Start with over 100 recipes',
      text: 'From quick breakfasts to weekend paella, each with a photo, calories and protein. Save the ones you like as your own and change them as you wish.',
      /** By the photo's name. */
      dishes: {
        pancakes: 'Fluffy buttermilk pancakes',
        sushi: 'Salmon sushi bowl',
        paella: 'Shrimp and pea paella',
        borscht: 'Beet borscht with white beans',
      },
    },
    talk: {
      title: 'Decide in a chat',
      text: 'Your AI assistant knows what you cook, what you like and what you always buy. Ask it for an idea, pick one, and what is missing goes on your list.',
      /** The person and the assistant in turns. */
      lines: [
        'What should I cook tonight? Something quick, with plenty of protein.',
        'Two of your recipes fit: prawn tacos with avocado (25 min, 34 g protein) and shakshuka with feta (25 min, 27 g).',
        'The tacos. We have tortillas. Add milk and coffee too.',
        'Done: prawns, avocado, limes, milk and coffee are on your list. Enjoy the tacos!',
      ],
    },
    list: {
      title: 'Buy it all in one trip',
      text: 'Everyone at home shares one list and sees each other’s recipes. The list is sorted the way the shop is, and you can tick things off even without a signal.',
      usual: 'What you always buy is saved as usual, one tap away from the list.',
      label: 'A sample list',
      items: { prawns: 'prawns', avocado: 'avocado', lime: 'lime', milk: 'milk', coffee: 'coffee' },
    },
    pickUp: {
      title: 'Or just pick it up',
      text: 'If there is an MCP for your shop, connect it to your AI assistant next to CEPI. It finds what is on your list and fills the cart. You check out, then pick it up or have it delivered.',
      lines: [
        'Order what’s on our list.',
        'I found all of it: prawns, avocado, limes, milk and coffee, €24.60 together. Shall I fill the cart?',
        'Yes, please.',
        'Your cart is ready. Check out and choose when to pick it up.',
      ],
    },
    steps: {
      title: 'How it works',
      list: [
        { name: 'Sign in', text: 'Open the invite link someone sent you and sign in with Google.' },
        {
          name: 'Connect your AI assistant',
          text: 'Add CEPI once to ChatGPT, Claude or another app that supports MCP. Some need a paid plan for it.',
        },
        {
          name: 'Say what you feel like',
          text: 'It suggests meals, saves recipes and fills your list. You find it all in CEPI, on your phone too.',
        },
      ],
    },
    tonight: 'What’s for dinner tonight?',
    start: 'Get started',
    invitation: 'CEPI is by invitation. Ask someone who uses it for a link.',
  },

  gallery: {
    whose: 'Whose recipes',
    household: 'Household',
    mine: 'Mine',
    public: 'Public',
    noneOfYourOwn: 'No recipes of your own yet',
    noneOfYourOwnText: 'Recipes you save with your AI assistant show up here, and so do your copies of other recipes.',
    sample: 'Or start with one of these',
    find: 'Find a recipe',
    count: (n: number) => `${n} ${n === 1 ? 'recipe' : 'recipes'}`,
    filters: 'Filters',
    meal: 'Meal',
    timeAndNutrition: 'Time and nutrition',
    quick: { name: 'Quick', limit: 'up to 20 min' },
    light: { name: 'Light', limit: 'up to 450 kcal' },
    protein: { name: 'High protein', limit: '30 g or more' },
    /** How many recipes the filters can't judge. */
    leftOut(n: number, lacking: Lacking[]): string {
      const [count, they] = n === 1 ? ['1 recipe is', 'it has'] : [`${n} recipes are`, 'they have']
      return `${count} left out because ${they} no ${lacking.map((each) => lacks[each]).join(' or ')} yet.`
    },
    /** When all of those are the user's own. */
    askAssistant: 'Ask your AI assistant to fill that in.',
    askOwners: "Each recipe's owner can ask their AI assistant to fill that in.",
    noMatch: 'No recipe matches',
    noMatchFor: (words: string) => `None that has “${words}” fits these filters.`,
    noMatchAll: 'None fits all of these filters.',
    clear: 'Clear filters',
    notFound: (words: string) => `No recipe has “${words}” in its title or description.`,
    totalTime: 'Total time: ',
    from: (name: string) => `From ${name}`,
    estimate: 'Estimate per serving: ',
    noPublic: 'No public recipes yet',
    noPublicText: 'Recipes that everyone in CEPI can try will show up here.',
    allPublic: 'See all public recipes',
  },

  recipe: {
    notFound: "There is no recipe at this address, or you can't read it.",
    notPublic: "It isn't public, or not any more.",
    linkOff: "This link doesn't work, or it has been turned off.",
    from: (name: string) => `From ${name}`,
    sharedBy: (name: string) => `Shared by ${name}`,
    more: 'More for this recipe',
    share: 'Share',
    delete: 'Delete',
    servings: 'Servings',
    prep: 'Prep',
    cook: 'Cook',
    goodFor: 'Good for',
    ingredients: 'Ingredients',
    steps: 'Steps',
    notes: 'Notes',
    fewerServings: 'Fewer servings',
    moreServings: 'More servings',
    servingCount: servings,
    resetTo: (n: number) => `Reset to ${n}`,
    deleteTitle: (title: string) => `Delete “${title}”?`,
    deleteText: 'The recipe and its photo will be gone for good, also for everyone else who can read it.',
    deleteFailed: (why: string) => `That didn't work. ${why}`,
    noPhoto: 'No photo',
    photoBeingMade: 'Photo being made',
    noNutrition: 'No nutrition yet. Ask your AI assistant to estimate it, or fill it in under Edit.',
    perServing: 'Per serving',
    estimate: '(estimate)',
    outdated: 'The ingredients or servings changed after this was estimated, so it may no longer match.',
    outdatedFix: 'Correct or confirm it under Edit, or ask your AI assistant to estimate it again.',
    saveCopy: 'Save a copy',
    notSaved: (why: string) => `Not saved: ${why}`,
    signInToSave: 'Sign in to save a copy',
  },

  share: {
    title: (title: string) => `Share “${title}”`,
    on: 'Anyone with this link can read the recipe and sees your name. Turned off, it stops working for good.',
    turnOff: 'Turn off the link',
    off: 'With a link, anyone can read the recipe without signing in, and sees your name. Whoever uses CEPI can save a copy. Your household reads it anyway.',
    create: 'Create a link',
  },

  photo: {
    wish: 'A wish for the photo',
    wishExample: 'in a blue bowl, seen from above',
    left: (left: number, perMonth: number) => `${left} of ${perMonth} left this month`,
    noneLeft: (perMonth: number, newOn: string) =>
      `This month's ${perMonth} generated photos are used up. There are new ones from ${day(newOn)}. You can still add a photo of your own.`,
    making: 'Making the photo… Usually about 10 seconds. You can leave this page.',
    tryAgain: 'Try again',
    generate: 'Generate photo',
  },

  shopFor: {
    add: 'Add to groceries',
    added: (link: Wrap): ReactNode => <>Added. {link('See the groceries')}</>,
    title: (title: string) => `Shop for “${title}”`,
    servings: 'Servings to cook',
    wrongServings: (max: number) => `Write a whole number from 1 to ${max}.`,
    oneLess: 'One serving less',
    oneMore: 'One serving more',
    toBuy: 'To buy',
    toBuyHint: 'Untick what you have. CEPI remembers it for the next recipe.',
    had: 'You had these last time',
    hadHint: 'Tick what you’re out of.',
    optional: 'Optional',
  },

  groceries: {
    count: (n: number): string => (n === 1 ? 'thing to buy' : 'things to buy'),
    usualCount: (n: number): string => (n === 1 ? 'usual item' : 'usual items'),
    loading: 'Loading the groceries…',
    offline: "CEPI can't be reached. Check your connection.",
    offlineTicks: 'No connection. You can go on ticking: it is kept here and sent when the connection is back.',
    invalid: "CEPI can't save this. Check what you typed.",
    notThere: (name: string) => `“${name}” isn't there any more.`,
    removed: (name: string) => `Removed “${name}”.`,
    nowToBuy: (name: string) => `“${name}” is to buy now.`,
    notUsual: (name: string) => `“${name}” isn't usual any more.`,
    undo: 'Undo',
    which: 'Which groceries',
    toBuy: (n: number) => `To buy (${n})`,
    usual: (n: number) => `Usual (${n})`,
    nothingToBuy: 'Nothing to buy',
    nothingToBuyText: 'Add what a recipe needs on its page, go through what is usual, or type an item.',
    nothingUsual: 'Nothing usual yet',
    nothingUsualText:
      'Add what you always want to have, like milk or coffee. It stays here when you buy it, so you can go through it before you shop.',
    done: 'Done',
    doneCount: (n: number) => `Done (${n})`,
    doneHint: 'Bought, or at home already. These go by themselves; untick what you still need.',
    amountProblem: 'Write a number, like 2, 1.5 or ½.',
    addItem: 'Add an item',
    add: 'Add',
    usualAlready: 'It is usual already.',
    /** `amounts` is empty when nobody said how much. */
    toBuyAlready: (amounts: string) =>
      `It is to buy already${amounts && ` (${amounts})`}. An amount is added to it.`,
    whereIs: (name: string) => `Where is “${name}” in the shop?`,
    toBuyMark: 'to buy',
    addToBuy: (name: string) => `Add ${name} to buy`,
    takeOffUsual: (name: string) => `Take ${name} off usual`,
    editItem: (name: string) => `Edit ${name}`,
    section: 'Shop section',
    note: 'Note',
    noteExample: 'the big pack',
    noteExampleHome: 'open, use soon',
    usualCheck: 'Usual: we always want to have this',
  },

  household: {
    whoShares: 'Who shares this list',
    yours: 'Your household',
    add: 'Add member',
    /** The user and these. */
    share: (others: string[]) => `${LIST.format(['You', ...others])} share this list`,
    shareText: (others: number) => `What one of you changes, the ${others === 1 ? 'other sees' : 'others see'}.`,
    waiting: (email: string, more: number) => `Waiting for ${email}${more > 0 ? ` and ${more} more` : ''}`,
    waitingText: 'You share the list as soon as they accept.',
    alone: 'Only you see this list',
    aloneText: 'Shop with someone? Add them and tick it off together.',
    members: 'Members',
    you: '(you)',
    leaveLabel: 'Leave the household',
    leave: 'Leave',
    leaveTitle: 'Leave the household?',
    leaveText:
      "You and the others won't see each other's recipes and preferences any more. Your own recipes and the copies you saved stay yours. The groceries stay with the others: you and your AI assistant start with empty ones.",
    removeLabel: (name: string) => `Remove ${name}`,
    removeTitle: (name: string) => `Remove ${name} from the household?`,
    removeText: (name: string) =>
      `${name} and the rest of you won't see each other's recipes and preferences any more. Everyone keeps their own recipes and the copies they saved. The groceries stay with you: ${name} starts with empty ones.`,
    invitations: 'Open invitations',
    invitedBy: (name: string) => `Invited by ${name}, not answered yet`,
    withdraw: 'Withdraw',
    withdrawLabel: (email: string) => `Withdraw the invitation for ${email}`,
    invitationsHint:
      "They see the invitation when they are signed in to CEPI with this Google address.",
    linksWaiting: (n: number) => (n === 1 ? "Your invite link isn't used yet" : `${n} invite links aren't used yet`),
    linksWaitingText: 'You share the list as soon as they join.',
    links: 'Unused invite links',
    linkFrom: (name: string, made: string, until: string) =>
      `Made by ${name} on ${shortDate(made)}, works until ${shortDate(until)}`,
    linkName: 'Invite link',
    cancelLink: 'Cancel',
    cancelLinkLabel: (made: string) => `Cancel the invite link made on ${shortDate(made)}`,
    whatIsShared: 'What a household shares',
    whatMembersSee: [
      'Everyone in a household sees all recipes of everyone in it, new ones too, and can save copies.',
      "Everyone's AI assistant can read the preferences of everyone in it: what they like and how they cook.",
      "Everyone in a household shares the groceries, and they and their AI assistants can change them. Whoever joins uses the household's, and their own are deleted. Whoever leaves starts with empty ones.",
      "Everyone's recipes and preferences stay their own: the others read them, but can't change them.",
      'Only you can change your recipes and your preferences, and you can leave at any time.',
    ],
  },

  addMember: {
    title: 'Add someone to your household',
    lead: 'Send them a link. It lets them into CEPI and into your household.',
    share: 'What you will share',
    shared: [
      { what: 'One grocery list:', text: 'everyone adds to it and ticks it off.' },
      { what: 'Your recipes:', text: 'others read and copy them, only you change yours.' },
      { what: 'Your preferences:', text: 'their AI assistant reads them, to suggest meals for everyone.' },
    ],
    replaces: 'When they join, your list replaces their own.',
    send: 'Send this link',
    forOne: 'It works for one person. Create another link for each person you add.',
    message: 'Join my household on CEPI:',
  },

  /** Invite links (`InviteSomeone`, `InviteLink`, `InvitePage`). */
  invite: {
    title: 'Invite someone to CEPI',
    text: (strong: Wrap, link: Wrap): ReactNode => (
      <>
        CEPI is by invitation. A link lets one person in, with recipes and groceries of their own. It doesn't add them to
        your household: for that, use {strong('Add member')} on {link('Groceries')}.
      </>
    ),
    signedOut: 'You have been signed out. Sign in again and try once more.',
    message: 'Join me on CEPI:',
    create: 'Create invite link',
    another: 'Create another link',
    send: 'Send link',
    copyNow: "Copy it now: CEPI can't show it again. It works for 7 days, until someone uses it.",
    unused: 'Links nobody has used yet',
    unusedLabel: 'Unused invite links',
    madeOn: (date: string) => `Made on ${shortDate(date)}`,
    worksUntil: (date: string) => `Works until ${shortDate(date)}`,
    cancel: 'Cancel',
    cancelLabel: (date: string) => `Cancel the link made on ${shortDate(date)}`,
    page: 'Invitation',
    loading: 'Loading the invitation…',
    couldntLoad: (why: string) => `Couldn't load this invitation. ${why}`,
    gone: "This link doesn't work",
    goneText: 'An invite link works for one person and for 7 days. Ask whoever sent it to you for a new one.',
    someone: 'Someone who uses CEPI',
    toCepi: (name: string) => `${name} invites you to CEPI`,
    toHousehold: (name: string) => `${name} invites you to their household on CEPI`,
    toTheirHousehold: (name: string) => `${name} invites you to their household`,
    whatIsCepi: 'CEPI keeps your recipes and what you always buy, and helps you decide what to cook with your AI assistant.',
    whatIsAHousehold:
      "In a household you share one grocery list and see each other's recipes. You are asked before you join.",
    seeFirst: 'See what it means, then accept or decline.',
    notForYou: {
      own: {
        title: 'This is your own link',
        text: 'Send it to the person you want to invite. It still works for them.',
      },
      member: {
        title: 'You are in this household already',
        text: 'The link is still unused, so it works for someone else.',
      },
      has_access: {
        title: 'You can use CEPI already',
        text: 'The link is still unused, so it works for someone else.',
      },
    },
    goToGroceries: 'Go to the groceries',
  },

  invitation: {
    joined: (names: string[]) => `You are in a household with ${LIST.format(names)} now.`,
    seeGroceries: 'See the groceries',
    invites: (name: ReactNode): ReactNode => <>{name} invites you to a household.</>,
    see: 'See the invitation',
    title: (name: string) => `Join ${name} in a household?`,
    nameless: 'someone without a name',
    others: (names: string[]) => `Also in it: ${LIST.format(names)}.`,
    warning:
      "When you accept, your own groceries are deleted, and you use the household's. This can't be undone. Your usual items are added to the household's. Your recipes and preferences stay.",
    gone: 'This invitation is no longer there.',
    decline: 'Decline',
    accept: 'Accept',
  },

  settings: {
    loading: 'Loading your settings…',
    couldntLoad: (why: string) => `Couldn't load your settings. ${why}`,
    /** In both languages: someone may be looking for it in the wrong one. */
    language: 'Language / Jezik',
    languageHint: 'Your AI assistant writes new recipes in it too.',
    preferences: 'Preferences',
    preferencesHint:
      "What your AI assistant remembers about you: what you like and don't eat, who you cook for, how you shop. It reads this before it suggests anything, and adds to it when you ask or say yes.",
    preferencesOthers: 'The AI assistant of everyone in your household reads it too, so keep private things out.',
    preferencesExample:
      '- No coriander\n- Dinner on weekdays in under 30 minutes\n- We cook double on Sundays and eat leftovers on Mondays',
    saved: 'Saved',
    connect: 'Connect your AI assistant',
    connectText: 'Then it can save the recipes you agree on, use your preferences and keep your groceries up to date.',
    connected: 'Your AI assistant',
    connectedText: 'It can use your recipes, preferences and groceries.',
    apps: 'Connected apps',
    connectAnother: 'Connect another app',
    connectedOn: (connected: string, used: string) =>
      `Connected ${shortDate(connected)}, last used ${DATE_TIME.format(new Date(used))}`,
    disconnect: 'Disconnect',
    disconnectLabel: (app: string) => `Disconnect ${app}`,
    disconnectTitle: (app: string) => `Disconnect ${app}?`,
    disconnectText: "It can't use your recipes, preferences and groceries any more, until you connect it again.",
    stillConnected: (app: string, why: string) => `${app} is still connected. ${why}`,
    appsHint: "It stays connected when you sign out of CEPI.",
    account: 'Your account',
    privacy: (link: Wrap): ReactNode => <>What CEPI keeps about you is on the {link('privacy page')}.</>,
    deleteAccount: 'Delete account',
    deleteTitle: 'Delete your account?',
    deleteText:
      'This deletes your recipes with their photos and links, your preferences and the apps you connected. It can’t be undone. Copies of your recipes that others saved stay theirs.',
    deleteAlone: 'Your groceries are deleted too.',
    deleteShared: 'The groceries stay with the others in your household.',
    deleteAgain: 'If someone invited you to CEPI, you need a new invite link to come back.',
    notDeleted: (why: string) => `Your account wasn't deleted: ${why}`,
  },

  /** The empty Recipes page. */
  start: {
    title: 'No recipes yet',
    text: 'You use CEPI by talking to your AI assistant. The recipes and groceries you agree on show up here.',
    connect: 'Connect your AI assistant',
    isConnected: 'An AI app is connected.',
    inSettings: (link: Wrap): ReactNode => <>How to do it is in {link('Settings')}.</>,
    ask: 'Ask for your first recipes',
    askText: 'Start a chat in your AI assistant and send it this, or say it your way:',
    message: 'Ask me what I like to eat, then suggest five recipes and save the ones I pick to CEPI.',
  },

  /** How to connect an AI app: on the empty Recipes page and in Settings. */
  connecting: {
    add: 'In the AI app you use, add this address as an MCP server, then sign in to CEPI when it asks. Some apps call it a connector or a plugin.',
    help: 'See how to do it in:',
    anyApp: 'Any app that supports MCP works, though not always on every plan.',
  },

  /** What CEPI keeps, in plain words: it has to be true of the code (`models.py` in the backend). */
  privacy: {
    page: 'Privacy',
    lead: 'CEPI keeps what it needs to work, and nothing to follow you around: no ads, no analytics, and nothing is sold.',
    parts: [
      {
        title: 'What CEPI keeps',
        lines: [
          'From Google, when you sign in: your name, email address, profile picture and Google’s ID for your account. CEPI never gets your password.',
          'What you and your AI assistant save: recipes and photos, preferences, groceries and what was bought.',
          'Who is in your household, invitations you sent, who invited you to CEPI, and which apps you connected and when they were last used.',
          'It is there to run CEPI for you, for as long as you have an account.',
        ],
      },
      {
        title: 'Who sees it',
        lines: [
          'The people in your household see your name or email address, your picture, your recipes and the groceries. Their AI assistants can read your preferences too.',
          'Whoever has a recipe’s link can read that recipe, until you turn the link off.',
          'An AI app you connect reads what it needs to help you, and gets small copies of the photos when it shows your recipes. What happens to it there is up to that app and its privacy policy.',
          'When you ask for a generated photo, the recipe goes to Google, which makes the picture. Your name doesn’t.',
          'Whoever runs this CEPI can technically reach what is stored on its server.',
        ],
      },
      {
        title: 'In your browser',
        lines: [
          'Cookies that CEPI needs: one keeps you signed in for up to 30 days, one is there while you sign in, and one remembers your language.',
          'Ticks on the groceries wait in your browser until they are sent.',
          'Profile pictures are loaded from Google.',
          'To stop abuse, CEPI counts sign-ins by internet address for up to an hour, in memory only. Error logs on the server may contain an address for a while.',
        ],
      },
    ],
    rights: 'Your data is yours',
    rightsText:
      'You can correct your recipes and preferences in the app, and delete your account with everything in it in Settings, at once. You can also ask for a copy of your data, and complain to your data protection authority.',
    write: (email: ReactNode): ReactNode => <>For questions or a copy of your data, write to {email}.</>,
    ask: 'For questions or a copy of your data, ask whoever runs this CEPI.',
  },

  connect: {
    page: 'Connect an app',
    /** An app that didn't say what it is called. */
    nameless: 'An app without a name',
    couldntLoad: (why: string) => `Couldn't load this page. ${why}`,
    tooOld: 'This request is no longer valid',
    tooOldText: 'Go back to the app you came from and connect again.',
    allowed: (app: string) => `${app} is allowed`,
    notConnected: 'Not connected',
    sentBack: (link: Wrap): ReactNode => (
      <>You are being sent back to it. If nothing happens, {link('continue here')}.</>
    ),
    question: (app: string) => `Allow “${app}” to use your CEPI?`,
    ableTo: 'It will be able to:',
    abilities: [
      'read, add and change your recipes',
      'read and change your preferences: what you like and how you cook',
      "read and change your household's groceries",
      'read the recipes and preferences of everyone in your household',
    ],
    unable: "It can't delete recipes. You can disconnect it at any time in Settings.",
    account: 'Your account',
    returnsTo: 'You will be sent back to',
    thisComputer: '(an app on this computer)',
    warning: (app: string, onThisComputer: boolean) =>
      `Any app can call itself “${app}”. Allow it only if you just started connecting it yourself${
        onThisComputer ? ', on this computer.' : ' and you know this address.'
      }`,
    allow: 'Allow',
  },

  form: {
    title: 'Edit recipe',
    notYours: 'There is no recipe at this address among yours.',
    name: 'Title',
    description: 'Description',
    language: 'Language of the recipe',
    servings: 'Servings',
    prep: 'Prep time (minutes)',
    cook: 'Cook time (minutes)',
    goodFor: 'Good for',
    photo: 'Photo',
    replacePhoto: 'Replace photo',
    addPhoto: 'Add photo',
    removePhoto: 'Remove photo',
    photoBeingMade: "A photo is being made. It will be on the recipe's page.",
    saveAndGenerate: 'Save and generate photo',
    addGroup: 'Add group',
    noGroup: 'Ingredients without a group',
    group: (heading: string) => `Group ${heading}`.trim(),
    groupHeading: 'Group heading',
    groupExample: 'For the sauce',
    removeHeading: 'Remove heading',
    addIngredient: 'Add ingredient',
    ingredientLabel: (n: number) => `Ingredient ${n}`,
    item: 'Item',
    extra: 'Extra text',
    extraExample: 'large, diced',
    isOptional: 'Optional',
    /** What the buttons move or remove, for their names. */
    ingredient: (n: number) => `ingredient ${n}`,
    groupNamed: (heading: string) => `group ${heading || 'this group'}`,
    moveUp: (what: string) => `Move ${what} up`,
    moveDown: (what: string) => `Move ${what} down`,
    removeIt: (what: string) => `Remove ${what}`,
    step: { label: (n: number) => `Step ${n}`, one: (n: number) => `step ${n}`, add: 'Add step' },
    note: { label: (n: number) => `Note ${n}`, one: (n: number) => `note ${n}`, add: 'Add note' },
    nutrition: 'Nutrition per serving',
    nutritionHint: 'An estimate: all four values, or none.',
    stillRight: 'These values are still right',
    notSavedYet: 'Not saved yet: some fields need another look.',
    notSavedSignedOut: 'Not saved: you have been signed out. Nothing you typed is lost.',
    notSavedGone: 'Not saved: this recipe no longer exists. It may have been deleted in another tab.',
    notSaved: (why: string) => `Not saved. ${why}`,
    photoNotSaved: (why: string) => `The recipe is saved, but the change to its photo isn't. ${why}`.trim(),
    photoNotStarted: (why: string) => `The recipe is saved, but making a photo hasn't started. ${why}`,
    signInAgain: (link: Wrap): ReactNode => (
      <>{link('Sign in again in another tab')}, then come back here and save again.</>
    ),
  },
  /** What is wrong with a field, by the API's type of problem. */
  fieldProblems: {
    missing: 'Fill this in.',
    tooLong: (max: unknown) => `Too long: at most ${max} characters.`,
    wholeNumber: 'Write a whole number.',
    number: 'Write a number like 200, 0.5, ½, 1 1/2 or 2–3.',
    atMost: (max: unknown) => `At most ${max}.`,
    atLeast: (min: unknown) => `At least ${min}.`,
    amountMissing: 'Add an amount, or take the unit out.',
    notPositive: 'Must be more than 0.',
    rangeReversed: 'The second number must be the larger one.',
    unitMissing: 'Choose a unit; things you count are “piece”.',
    emptyGroup: 'Add an ingredient, or remove the heading.',
    noIngredients: 'Add at least one ingredient.',
    noSteps: 'Add at least one step.',
    tooMany: (max: unknown) => `Too many: at most ${max}.`,
    tooManyLines: (max: unknown) => `Too many ingredients: at most ${max}.`,
    recipeTooLong: 'The recipe is too long. Shorten it.',
    badCharacter: 'There is a character here that can’t be saved. Type it again.',
    other: 'This needs another look.',
  },
}

export type Texts = typeof en
