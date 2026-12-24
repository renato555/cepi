// Informal "ti". Names and other things that are filled in stay in the nominative, and nothing says whether someone is
// a man or a woman: hence "Dijeli: Ana" and "Uklonjeno: „mlijeko”". One word per thing: namirnice, recept, kućanstvo,
// preferencije, uobičajeno, porcije, odjel, AI asistent.

import type { Texts } from './en'

const LIST = new Intl.ListFormat('hr-HR', { type: 'conjunction' })
const DAY = new Intl.DateTimeFormat('hr-HR', { day: 'numeric', month: 'long' })
const DATE = new Intl.DateTimeFormat('hr-HR', { dateStyle: 'medium' })
const DATE_TIME = new Intl.DateTimeFormat('hr-HR', { dateStyle: 'medium', timeStyle: 'short' })
const shortDate = (date: string) => DATE.format(new Date(date))
const WHOLE = new Intl.NumberFormat('hr-HR', { maximumFractionDigits: 0 })
const ONE_DECIMAL = new Intl.NumberFormat('hr-HR', { maximumFractionDigits: 1 })
const PLURAL = new Intl.PluralRules('hr-HR')

/**
 * The noun's form after a number: "1 žlica", "2 žlice", "5 žlica". After a fraction it is the genitive singular
 * ("1½ žlice"), which looks like `few` for every noun here; Intl would say `other`.
 */
export function croatianForm(n: number, one: string, few: string, other: string): string {
  if (!Number.isInteger(n)) return few
  const form = PLURAL.select(n)
  return form === 'one' ? one : form === 'few' ? few : other
}

const UNITS: Record<string, [string, string, string]> = {
  tsp: ['žličica', 'žličice', 'žličica'],
  tbsp: ['žlica', 'žlice', 'žlica'],
  cup: ['šalica', 'šalice', 'šalica'],
  piece: ['kom', 'kom', 'kom'],
  clove: ['češanj', 'češnja', 'češnjeva'],
  can: ['konzerva', 'konzerve', 'konzervi'],
  sheet: ['list', 'lista', 'listova'],
  handful: ['šaka', 'šake', 'šaka'],
  pinch: ['prstohvat', 'prstohvata', 'prstohvata'],
  bunch: ['vezica', 'vezice', 'vezica'],
}

/** "2027-01-01" → "1. siječnja". */
const day = (iso: unknown) => DAY.format(new Date(`${iso}T00:00:00`))


export const hr: Texts = {
  // --- used in many places ---
  list: (names) => LIST.format(names),
  number: (value, decimal) => (decimal ? ONE_DECIMAL : WHOLE).format(value),
  minutes(total) {
    const hours = Math.floor(total / 60)
    const rest = total % 60
    if (hours && rest) return `${hours} h ${rest} min`
    return hours ? `${hours} h` : `${rest} min`
  },
  unit: (unit, amount) => (UNITS[unit] ? croatianForm(amount, ...UNITS[unit]) : unit),
  meals: { breakfast: 'Doručak', lunch: 'Ručak', dinner: 'Večera', snack: 'Međuobrok' },
  sections: {
    produce: 'Voće i povrće',
    'meat and fish': 'Meso i riba',
    'dairy and eggs': 'Mliječni proizvodi i jaja',
    bakery: 'Kruh i peciva',
    'pasta, rice and baking': 'Tjestenina, riža i brašno',
    'tins and jars': 'Konzerve i staklenke',
    'oils, sauces and spices': 'Ulja, umaci i začini',
    'snacks and sweets': 'Grickalice i slatkiši',
    drinks: 'Pića',
    frozen: 'Smrznuto',
    household: 'Kućanske potrepštine',
    'personal care': 'Osobna njega',
    'baby and pets': 'Bebe i ljubimci',
    other: 'Ostalo',
  },
  shortSections: {
    produce: 'Voće i povrće',
    'meat and fish': 'Meso i riba',
    'dairy and eggs': 'Mliječno i jaja',
    bakery: 'Kruh',
    'pasta, rice and baking': 'Tjestenina i brašno',
    'tins and jars': 'Konzerve',
    'oils, sauces and spices': 'Ulja i začini',
    'snacks and sweets': 'Slatko i slano',
    drinks: 'Pića',
    frozen: 'Smrznuto',
    household: 'Za dom',
    'personal care': 'Osobna njega',
    'baby and pets': 'Bebe i ljubimci',
    other: 'Ostalo',
  },
  nutrients: { calories: 'Kalorije', protein: 'Proteini', carbs: 'Ugljikohidrati', fat: 'Masti' },
  nutrientAmount: (nutrient, number) =>
    ({
      calories: `${number} kcal`,
      protein: `${number} g proteina`,
      carbs: `${number} g ugljikohidrata`,
      fat: `${number} g masti`,
    })[nutrient],
  optional: '(po želji)',
  loading: 'Učitavanje…',
  loadingRecipe: 'Učitavanje recepta…',
  loadingRecipes: 'Učitavanje recepata…',
  back: 'Natrag',
  cancel: 'Odustani',
  done: 'Gotovo',
  edit: 'Uredi',
  remove: 'Ukloni',
  save: 'Spremi',
  saving: 'Spremanje…',
  notNow: 'Ne sada',
  amount: 'Količina',
  unitLabel: 'Jedinica',
  recipeNotFound: 'Recept nije pronađen',
  couldntLoadRecipe: (why) => `Recept se ne može učitati. ${why}`,
  couldntLoadRecipes: (why) => `Recepti se ne mogu učitati. ${why}`,

  // --- when something doesn't work ---
  problems: {
    unreachable: 'CEPI trenutačno nije dostupan. Provjeri vezu i pokušaj ponovno.',
    wentWrong: (status) =>
      status === null ? 'Nešto je pošlo po zlu. Pokušaj ponovno.' : `Nešto je pošlo po zlu (greška ${status}). Pokušaj ponovno.`,
    signedOut: 'Tvoja prijava je istekla.',
    gone: 'Ovo više ne postoji.',
    recipeGone: 'Ovaj recept više ne postoji.',
    recipeGoneOrClosed: 'Ovaj recept više ne postoji ili ti više nije dostupan.',
    invalid: 'Nešto od upisanog treba ispraviti.',
    cantReach: (why) => `CEPI se trenutačno ne može otvoriti. ${why}`,
  },
  refusals: {
    in_household_with_others: () => 'Već dijeliš kućanstvo s drugima. Prvo ga napusti na stranici Namirnice, a zatim prihvati ovu pozivnicu.',
    too_many_items: ({ max }) =>
      `Na popisu namirnica ima mjesta za najviše ${max}. Ništa nije promijenjeno; prvo nešto ukloni.`,
    item_is_gone: () => 'Ovo se više ne može vratiti. Dodaj ponovno.',
    photo_too_large: ({ max_mb }) => `Fotografija je veća od ${max_mb} MB.`,
    photo_too_many_pixels: () => 'Fotografija ima previše piksela. Odaberi manju verziju.',
    photo_wrong_type: () => 'Ova datoteka nije slika u formatu JPEG, PNG ili WebP.',
    photo_unreadable: () => 'Fotografija se ne može otvoriti; datoteka je možda oštećena.',
    photos_off: () => 'Izrada fotografija nije uključena u ovom CEPI-ju.',
    photos_busy: () => 'CEPI upravo obrađuje druge fotografije. Pokušaj ponovno za koji trenutak.',
    too_many_uploads: () => 'Previše fotografija u kratkom vremenu. Pokušaj ponovno kasnije.',
    has_photo: () => 'Ovaj recept već ima fotografiju. Prvo je ukloni pod Uredi.',
    photo_being_made: () => 'Fotografija za ovaj recept već se izrađuje.',
    photos_used_up: ({ per_month, new_on }) =>
      `Iskorištene su sve fotografije za ovaj mjesec (${per_month}). Nove te čekaju od ${day(new_on)}. Svoju fotografiju možeš dodati i dalje.`,
  },
  photoProblems: {
    refused: 'Ovu fotografiju nije moguće izraditi. Možda pomogne drukčiji opis.',
    unavailable: 'Izrada fotografija trenutačno nije dostupna. Pokušaj kasnije.',
    failed: 'Fotografija nije uspjela. Pokušaj ponovno.',
    interrupted: 'Izrada fotografije je prekinuta. Pokušaj ponovno.',
  },
  authErrors: {
    not_invited: 'U CEPI se ulazi uz pozivnicu, a ovaj Google račun je još nema. Zatraži poveznicu od nekoga tko koristi CEPI.',
    unverified: 'E-mail adresa ovog Google računa nije potvrđena pa prijava nije moguća.',
    state: 'Prijava je istekla ili je započeta u drugom prozoru. Pokušaj ponovno.',
    cancelled: 'Prijava je otkazana.',
    google: 'Prijava putem Googlea nije uspjela. Pokušaj ponovno.',
    not_configured: 'Prijava putem Googlea ovdje još nije postavljena.',
    too_many_sign_ins: 'Previše prijava s tvoje mreže u kratkom vremenu. Pokušaj ponovno kasnije.',
    conflict: 'Ova e-mail adresa već pripada drugom CEPI računu.',
    other: 'Prijava nije uspjela. Pokušaj ponovno.',
  },

  // --- the pages' frame ---
  pages: 'Stranice',
  recipes: 'Recepti',
  groceriesPage: 'Namirnice',
  settingsPage: 'Postavke',
  signIn: 'Prijava',
  signOut: 'Odjava',
  pageNotFound: 'Stranica nije pronađena',
  goToRecipes: 'Na moje recepte',
  closeDialog: 'Zatvori prozor',
  suggestions: 'Prijedlozi',
  leave: {
    title: 'Izaći bez spremanja?',
    confirm: 'Izađi',
    stay: 'Nastavi uređivati',
    text: 'Promjene koje nisu spremljene bit će izgubljene.',
  },
  copy: {
    copy: 'Kopiraj',
    copied: 'Kopirano',
    link: 'Kopiraj poveznicu',
    address: 'Kopiraj adresu',
    message: 'Kopiraj poruku',
  },

  landing: {
    title: 'Kuhaj što voliš',
    lead: 'CEPI čuva tvoje recepte, ukuse i namirnice. AI asistent uz njih predlaže što jesti, a ono što treba kupiti stavlja na popis.',
    signIn: 'Prijavi se putem Googlea',
    feelLike: 'Što ti se jede?',
    dishes: {
      lemon: { name: 'Limun', dish: 'Piletina s limunom i orzom' },
      tomato: { name: 'Rajčica', dish: 'Šakšuka s fetom' },
      avocado: { name: 'Avokado', dish: 'Tacosi s kozicama i avokadom' },
      orange: { name: 'Naranča', dish: 'Losos s narančom i komoračem' },
      pepper: { name: 'Paprika', dish: 'Punjene paprike s pireom' },
    },
    film: {
      title: 'CEPI u jednoj minuti',
      play: 'Pokreni s glazbom',
      label:
        'Film: netko kaže što voli, a AI asistent predloži tacose s kozicama i spremi recept. Što treba kupiti ide na popis, uz ono što se uvijek kupuje. U trgovini se stavljaju kvačice, ili asistent napuni košaricu trgovine, pa ostaje dovršiti narudžbu i autom doći po nju.',
    },
    recipes: {
      title: 'Kreni od više od 100 recepata',
      text: 'Od brzih doručaka do paelle za vikend, svaki s fotografijom, kalorijama i proteinima. Spremi one koji ti se sviđaju kao svoje i mijenjaj ih kako želiš.',
      dishes: {
        pancakes: 'Američke palačinke s mlaćenicom',
        sushi: 'Sushi zdjela s lososom',
        paella: 'Paella s kozicama i graškom',
        borscht: 'Boršč od cikle s bijelim grahom',
      },
    },
    talk: {
      title: 'Odluči u razgovoru',
      text: 'AI asistent zna što kuhaš, što voliš i što uvijek kupuješ. Pitaj ga za ideju, odaberi jednu, a ono što nedostaje ide na popis.',
      lines: [
        'Što da večeras skuham? Nešto brzo, s puno proteina.',
        'Odgovaraju dva tvoja recepta: tacosi s kozicama i avokadom (25 min, 34 g proteina) i šakšuka s fetom (25 min, 27 g).',
        'Može tacosi. Tortilje imamo. Dodaj i mlijeko i kavu.',
        'Gotovo: kozice, avokado, limeta, mlijeko i kava su na popisu. Dobar tek!',
      ],
    },
    list: {
      title: 'Sve kupi odjednom',
      text: 'Svi ukućani dijele jedan popis i vide recepte jedni drugih. Popis je složen redom kojim ideš kroz trgovinu, a kvačice možeš stavljati i kad nema signala.',
      usual: 'Ono što uvijek kupuješ spremljeno je kao uobičajeno i na popis ide jednim dodirom.',
      label: 'Primjer popisa',
      items: { prawns: 'kozice', avocado: 'avokado', lime: 'limeta', milk: 'mlijeko', coffee: 'kava' },
    },
    pickUp: {
      title: 'Ili samo pokupi',
      text: 'Ako za tvoju trgovinu postoji MCP, poveži ga s AI asistentom uz CEPI. Asistent pronađe što je na popisu i napuni košaricu. Ti dovršiš narudžbu, a onda je pokupiš ili čekaš dostavu.',
      lines: [
        'Naruči što je na popisu.',
        'Sve je dostupno: kozice, avokado, limeta, mlijeko i kava, ukupno 24,60 €. Da napunim košaricu?',
        'Može.',
        'Košarica je spremna. Dovrši narudžbu i odaberi kad ćeš je pokupiti.',
      ],
    },
    steps: {
      title: 'Kako radi',
      list: [
        { name: 'Prijavi se', text: 'Otvori pozivnicu koju ti je netko poslao i prijavi se putem Googlea.' },
        {
          name: 'Poveži AI asistenta',
          text: 'Jednom dodaj CEPI u ChatGPT, Claude ili drugu aplikaciju koja podržava MCP. Neke za to traže plaćeni paket.',
        },
        {
          name: 'Reci što ti se jede',
          text: 'Asistent predlaže jela, sprema recepte i puni popis. Sve te čeka u CEPI-ju, i na mobitelu.',
        },
      ],
    },
    tonight: 'Što je večeras za večeru?',
    start: 'Započni',
    invitation: 'U CEPI se ulazi uz pozivnicu. Zatraži poveznicu od nekoga tko ga koristi.',
  },

  gallery: {
    whose: 'Čiji recepti',
    household: 'Kućanstvo',
    mine: 'Moji',
    public: 'Javni',
    noneOfYourOwn: 'Još nemaš svojih recepata',
    noneOfYourOwnText: 'Ovdje se pojavljuju recepti koje spremiš uz AI asistenta i tvoje kopije drugih recepata.',
    sample: 'Ili kreni od nekog od ovih',
    find: 'Pronađi recept',
    count: (n) => `${n} ${croatianForm(n, 'recept', 'recepta', 'recepata')}`,
    filters: 'Filtri',
    meal: 'Obrok',
    timeAndNutrition: 'Vrijeme i nutritivne vrijednosti',
    quick: { name: 'Brzo', limit: 'do 20 min' },
    light: { name: 'Lagano', limit: 'do 450 kcal' },
    protein: { name: 'Puno proteina', limit: 'od 30 g' },
    leftOut(n, lacking) {
      const count = croatianForm(n, 'recept nije prikazan', 'recepta nisu prikazana', 'recepata nije prikazano')
      const what = lacking.map((each) => ({ meals: 'obrok', nutrition: 'nutritivne vrijednosti' })[each])
      return `${n} ${count} jer nedostaju podaci: ${LIST.format(what)}.`
    },
    askAssistant: 'Zamoli AI asistenta da ih dopuni.',
    askOwners: 'Za svoje recepte svatko može zamoliti AI asistenta da dopuni podatke.',
    noMatch: 'Nijedan recept ne odgovara',
    noMatchFor: (words) => `Nijedan recept s „${words}” ne odgovara ovim filtrima.`,
    noMatchAll: 'Nijedan ne odgovara svim odabranim filtrima.',
    clear: 'Poništi filtre',
    notFound: (words) => `Nijedan recept nema „${words}” u nazivu ni u opisu.`,
    totalTime: 'Ukupno vrijeme: ',
    from: (name) => `Dijeli: ${name}`,
    estimate: 'Procjena po porciji: ',
    noPublic: 'Još nema javnih recepata',
    noPublicText: 'Ovdje će se pojaviti recepti koje mogu isprobati svi u CEPI-ju.',
    allPublic: 'Pogledaj sve javne recepte',
  },

  recipe: {
    notFound: 'Na ovoj adresi nema recepta ili ti nije dostupan.',
    notPublic: 'Ovaj recept nije javan ili to više nije.',
    linkOff: 'Ova poveznica ne vrijedi ili je isključena.',
    from: (name) => `Recept dijeli ${name}`,
    sharedBy: (name) => `Recept dijeli ${name}`,
    more: 'Više za ovaj recept',
    share: 'Podijeli',
    delete: 'Izbriši',
    servings: 'Porcije',
    prep: 'Priprema',
    cook: 'Kuhanje',
    goodFor: 'Obrok',
    ingredients: 'Sastojci',
    steps: 'Koraci',
    notes: 'Bilješke',
    fewerServings: 'Manje porcija',
    moreServings: 'Više porcija',
    servingCount: (n) => `${n} ${croatianForm(n, 'porcija', 'porcije', 'porcija')}`,
    resetTo: (n) => `Vrati na ${n}`,
    deleteTitle: (title) => `Izbrisati „${title}”?`,
    deleteText: 'Recept i njegova fotografija bit će trajno izbrisani, i za sve druge koji ga mogu čitati.',
    deleteFailed: (why) => `Brisanje nije uspjelo. ${why}`,
    noPhoto: 'Nema fotografije',
    photoBeingMade: 'Fotografija se izrađuje',
    noNutrition: 'Još nema nutritivnih vrijednosti. Zamoli AI asistenta da ih procijeni ili ih upiši pod Uredi.',
    perServing: 'Po porciji',
    estimate: '(procjena)',
    outdated: 'Sastojci ili porcije promijenjeni su nakon ove procjene pa možda više nije točna.',
    outdatedFix: 'Ispravi je ili potvrdi pod Uredi, ili zamoli AI asistenta za novu procjenu.',
    saveCopy: 'Spremi kopiju',
    notSaved: (why) => `Nije spremljeno. ${why}`,
    signInToSave: 'Prijavi se i spremi kopiju',
  },

  share: {
    title: (title) => `Podijeli „${title}”`,
    on: 'Svatko s ovom poveznicom može čitati recept i vidi tvoje ime. Kad je isključiš, trajno prestaje vrijediti.',
    turnOff: 'Isključi poveznicu',
    off: 'S poveznicom svatko može čitati recept bez prijave i vidi tvoje ime. Tko koristi CEPI, može spremiti kopiju. Tvoje kućanstvo recept vidi i bez nje.',
    create: 'Izradi poveznicu',
  },

  photo: {
    wish: 'Opis fotografije',
    wishExample: 'u plavoj zdjeli, pogled odozgo',
    left: (left, perMonth) => `Ovaj mjesec preostalo: ${left} od ${perMonth}`,
    noneLeft: (perMonth, newOn) =>
      `Iskorištene su sve fotografije za ovaj mjesec (${perMonth}). Nove te čekaju od ${day(newOn)}. Svoju fotografiju možeš dodati i dalje.`,
    making: 'Fotografija se izrađuje… Obično traje oko 10 sekundi. Slobodno napusti ovu stranicu.',
    tryAgain: 'Pokušaj ponovno',
    generate: 'Izradi fotografiju',
  },

  shopFor: {
    add: 'Dodaj u namirnice',
    added: (link) => <>Dodano. {link('Pogledaj namirnice')}</>,
    title: (title) => `Što treba kupiti za „${title}”?`,
    servings: 'Koliko porcija kuhaš',
    wrongServings: (max) => `Upiši cijeli broj od 1 do ${max}.`,
    oneLess: 'Jedna porcija manje',
    oneMore: 'Jedna porcija više',
    toBuy: 'Za kupnju',
    toBuyHint: 'Makni kvačicu s onoga što imaš. CEPI će to zapamtiti za sljedeći recept.',
    had: 'Ovo je prošli put bilo kod kuće',
    hadHint: 'Označi ako je nečega ponestalo.',
    optional: 'Po želji',
  },

  groceries: {
    count: (n) => croatianForm(n, 'stvar za kupnju', 'stvari za kupnju', 'stvari za kupnju'),
    usualCount: (n) => croatianForm(n, 'uobičajena stvar', 'uobičajene stvari', 'uobičajenih stvari'),
    loading: 'Učitavanje namirnica…',
    offline: 'CEPI trenutačno nije dostupan. Provjeri vezu.',
    offlineTicks: 'Nema veze. Samo nastavi stavljati kvačice: ostaju ovdje i šalju se čim se veza vrati.',
    invalid: 'Ovo se ne može spremiti. Provjeri što piše u poljima.',
    notThere: (name) => `Više nije na popisu: „${name}”.`,
    removed: (name) => `Uklonjeno: „${name}”.`,
    nowToBuy: (name) => `Dodano za kupnju: „${name}”.`,
    notUsual: (name) => `Više nije uobičajeno: „${name}”.`,
    undo: 'Poništi',
    which: 'Koje namirnice',
    toBuy: (n) => `Za kupnju (${n})`,
    usual: (n) => `Uobičajeno (${n})`,
    nothingToBuy: 'Ništa za kupnju',
    nothingToBuyText: 'Dodaj sastojke sa stranice recepta, prođi kroz uobičajeno ili upiši što treba.',
    nothingUsual: 'Još nema ničega uobičajenog',
    nothingUsualText:
      'Dodaj ono što uvijek želiš imati kod kuće, na primjer mlijeko ili kavu. Ostaje ovdje i nakon kupnje, pa popis možeš proći prije svakog odlaska u trgovinu.',
    done: 'Riješeno',
    doneCount: (n) => `Riješeno (${n})`,
    doneHint: 'Kupljeno ili već kod kuće. Ovo nestaje samo od sebe; makni kvačicu s onoga što još treba.',
    amountProblem: 'Upiši broj, na primjer 2, 1,5 ili ½.',
    addItem: 'Što treba dodati',
    add: 'Dodaj',
    usualAlready: 'Ovo je već među uobičajenim.',
    toBuyAlready: (amounts) =>
      `Ovo je već za kupnju${amounts && ` (${amounts})`}. Količina će se pribrojiti.`,
    whereIs: (name) => `Gdje se u trgovini nalazi „${name}”?`,
    toBuyMark: 'za kupnju',
    addToBuy: (name) => `Dodaj za kupnju: ${name}`,
    takeOffUsual: (name) => `Ukloni iz uobičajenog: ${name}`,
    editItem: (name) => `Uredi: ${name}`,
    section: 'Odjel u trgovini',
    note: 'Bilješka',
    noteExample: 'veliko pakiranje',
    noteExampleHome: 'otvoreno, potrošiti uskoro',
    usualCheck: 'Uobičajeno: ovo uvijek želimo imati',
  },

  household: {
    whoShares: 'Tko dijeli ovaj popis',
    yours: 'Tvoje kućanstvo',
    add: 'Dodaj osobu',
    share: (others) => `Ovaj popis dijelite ${LIST.format(['ti', ...others])}`,
    shareText: () => 'Što god netko promijeni, vide svi.',
    waiting: (email, more) => `Čeka se odgovor: ${email}${more > 0 ? ` i još ${more}` : ''}`,
    waitingText: 'Popis ćete dijeliti čim pozivnica bude prihvaćena.',
    alone: 'Ovaj popis vidiš samo ti',
    aloneText: 'Kupujete zajedno? Dodaj svoje ukućane pa dijelite isti popis.',
    members: 'Ukućani',
    you: '(ti)',
    leaveLabel: 'Napusti kućanstvo',
    leave: 'Napusti',
    leaveTitle: 'Napustiti kućanstvo?',
    leaveText:
      'Ti i ostali više nećete vidjeti recepte i preferencije jedni drugih. Tvoji recepti i kopije koje imaš ostaju tvoji. Namirnice ostaju ostalima, a ti i tvoj AI asistent krećete s praznim popisom.',
    removeLabel: (name) => `Ukloni iz kućanstva: ${name}`,
    removeTitle: (name) => `Ukloniti iz kućanstva: ${name}?`,
    removeText: (name) =>
      `${name} i vi ostali više nećete vidjeti recepte i preferencije jedni drugih. Svatko zadržava svoje recepte i spremljene kopije. Namirnice ostaju vama, a ${name} kreće s praznim popisom.`,
    invitations: 'Otvorene pozivnice',
    invitedBy: (name) => `Pozivnicu šalje ${name}, još nema odgovora`,
    withdraw: 'Povuci',
    withdrawLabel: (email) => `Povuci pozivnicu: ${email}`,
    invitationsHint: 'Pozivnica se vidi nakon prijave u CEPI s ovom Google adresom.',
    linksWaiting: (n) =>
      `${n} ${croatianForm(n, 'pozivnica još nije iskorištena', 'pozivnice još nisu iskorištene', 'pozivnica još nije iskorišteno')}`,
    linksWaitingText: 'Popis ćete dijeliti čim vam se netko pridruži.',
    links: 'Neiskorištene pozivnice',
    linkFrom: (name, made, until) => `Šalje ${name}, izrađeno ${shortDate(made)}, vrijedi do ${shortDate(until)}`,
    linkName: 'Pozivnica',
    cancelLink: 'Poništi',
    cancelLinkLabel: (made) => `Poništi pozivnicu od ${shortDate(made)}`,
    whatIsShared: 'Što dijele članovi kućanstva',
    whatMembersSee: [
      'Svi u kućanstvu vide recepte svih ostalih, i one nove, i mogu spremiti njihove kopije.',
      'Svačiji AI asistent može čitati preferencije svih u kućanstvu: što vole i kako kuhaju.',
      'Namirnice su zajedničke: svi ih mogu mijenjati, i sami i preko AI asistenta. Tko se pridruži, koristi zajednički popis, a dotadašnji vlastiti se briše. Tko ode, kreće s praznim.',
      'Recepti i preferencije ostaju osobni: ostali ih čitaju, ali ih ne mogu mijenjati.',
      'Samo ti možeš mijenjati svoje recepte i preferencije, a kućanstvo možeš napustiti kad god želiš.',
    ],
  },

  addMember: {
    title: 'Dodaj nekoga u svoje kućanstvo',
    lead: 'Pošalji pozivnicu. Ona vodi u CEPI i u tvoje kućanstvo.',
    share: 'Što ćete dijeliti',
    shared: [
      { what: 'Jedan popis namirnica:', text: 'svi dodaju i stavljaju kvačice.' },
      { what: 'Tvoje recepte:', text: 'ostali ih čitaju i kopiraju, a mijenjaš ih samo ti.' },
      { what: 'Tvoje preferencije:', text: 'čita ih i njihov AI asistent, da predloži jela za sve.' },
    ],
    replaces: 'Tko se pridruži, umjesto vlastitog popisa koristi tvoj.',
    send: 'Pošalji ovu poveznicu',
    forOne: 'Vrijedi za jednu osobu. Za svaku sljedeću izradi novu.',
    message: 'Pridruži se mom kućanstvu u CEPI-ju:',
  },

  invite: {
    title: 'Pozovi nekoga u CEPI',
    text: (strong, link) => (
      <>
        U CEPI se ulazi uz pozivnicu. Jedna poveznica vrijedi za jednu osobu, koja dobiva vlastite recepte i namirnice.
        Za zajedničko kućanstvo odaberi {strong('Dodaj osobu')} na stranici {link('Namirnice')}.
      </>
    ),
    signedOut: 'Tvoja prijava je istekla. Prijavi se i pokušaj ponovno.',
    message: 'Pridruži mi se u CEPI-ju:',
    create: 'Izradi pozivnicu',
    another: 'Izradi još jednu pozivnicu',
    send: 'Pošalji poveznicu',
    copyNow: 'Kopiraj je odmah jer je CEPI ne može ponovno prikazati. Vrijedi 7 dana i može se iskoristiti samo jednom.',
    unused: 'Neiskorištene pozivnice',
    unusedLabel: 'Neiskorištene pozivnice u CEPI',
    madeOn: (date) => `Izrađeno ${shortDate(date)}`,
    worksUntil: (date) => `Vrijedi do ${shortDate(date)}`,
    cancel: 'Poništi',
    cancelLabel: (date) => `Poništi pozivnicu od ${shortDate(date)}`,
    page: 'Pozivnica',
    loading: 'Učitavanje pozivnice…',
    couldntLoad: (why) => `Pozivnica se ne može učitati. ${why}`,
    gone: 'Ova poveznica ne vrijedi',
    goneText: 'Pozivnica vrijedi za jednu osobu i traje 7 dana. Zatraži novu od osobe koja ti ju je poslala.',
    someone: 'Netko tko koristi CEPI',
    toCepi: (name) => `${name} te poziva u CEPI`,
    toHousehold: (name) => `${name} te poziva u svoje kućanstvo u CEPI-ju`,
    toTheirHousehold: (name) => `${name} te poziva u svoje kućanstvo`,
    whatIsCepi: 'CEPI čuva tvoje recepte i pamti što uvijek kupuješ, a uz AI asistenta ti pomaže odlučiti što kuhati.',
    whatIsAHousehold:
      'U kućanstvu dijelite jedan popis namirnica i vidite recepte jedni drugih. Prije pridruživanja pitat ćemo te slažeš li se.',
    seeFirst: 'Pogledaj što to znači, a zatim prihvati ili odbij.',
    notForYou: {
      own: { title: 'Ovo je tvoja pozivnica', text: 'Pošalji je osobi koju želiš pozvati. Za nju i dalje vrijedi.' },
      member: { title: 'Već si u ovom kućanstvu', text: 'Pozivnica nije iskorištena pa vrijedi za nekog drugog.' },
      has_access: { title: 'Već imaš pristup CEPI-ju', text: 'Pozivnica nije iskorištena pa vrijedi za nekog drugog.' },
    },
    goToGroceries: 'Na namirnice',
  },

  invitation: {
    joined: (names) => `Sada dijelite kućanstvo: ${LIST.format(['ti', ...names])}.`,
    seeGroceries: 'Pogledaj namirnice',
    invites: (name) => <>{name} te poziva u kućanstvo.</>,
    see: 'Pogledaj pozivnicu',
    title: (name) => `${name} te poziva u kućanstvo`,
    nameless: 'netko bez imena',
    others: (names) => `U kućanstvu su i: ${LIST.format(names)}.`,
    warning:
      'Kad prihvatiš, tvoje se namirnice brišu i koristiš zajedničke. To se ne može poništiti. Ono što ti je uobičajeno dodaje se zajedničkom popisu. Tvoji recepti i preferencije ostaju.',
    gone: 'Ova pozivnica više ne postoji.',
    decline: 'Odbij',
    accept: 'Prihvati',
  },

  settings: {
    loading: 'Učitavanje postavki…',
    couldntLoad: (why) => `Postavke se ne mogu učitati. ${why}`,
    language: 'Language / Jezik',
    languageHint: 'Na njemu AI asistent piše i nove recepte.',
    preferences: 'Preferencije',
    preferencesHint:
      'Što AI asistent pamti o tebi: što voliš i što ne jedeš, za koga kuhaš, kako kupuješ. Pročita to prije svakog prijedloga i dopuni kad to tražiš ili odobriš.',
    preferencesOthers: 'Čitaju ih i AI asistenti ostalih u kućanstvu, zato ovdje ne piši ništa privatno.',
    preferencesExample:
      '- Bez korijandera\n- Radnim danom večera za manje od 30 minuta\n- Nedjeljom kuhamo dvostruko, a ponedjeljkom jedemo ostatke',
    saved: 'Spremljeno',
    connect: 'Poveži AI asistenta',
    connectText: 'Tada može spremati recepte koje dogovorite, uzeti u obzir tvoje preferencije i voditi popis namirnica.',
    connected: 'Tvoj AI asistent',
    connectedText: 'Može koristiti tvoje recepte, preferencije i namirnice.',
    apps: 'Povezane aplikacije',
    connectAnother: 'Poveži još jednu aplikaciju',
    connectedOn: (connected, used) =>
      `Povezano ${shortDate(connected)}, zadnji put korišteno ${DATE_TIME.format(new Date(used))}`,
    disconnect: 'Prekini vezu',
    disconnectLabel: (app) => `Prekini vezu: ${app}`,
    disconnectTitle: (app) => `Prekinuti vezu: ${app}?`,
    disconnectText: 'Aplikacija više neće moći koristiti tvoje recepte, preferencije i namirnice dok je ponovno ne povežeš.',
    stillConnected: (app, why) => `${app} još uvijek ima pristup. ${why}`,
    appsHint: 'Veza ostaje i kad se odjaviš iz CEPI-ja.',
    account: 'Tvoj račun',
    privacy: (link) => <>Što CEPI čuva o tebi piše na stranici {link('Privatnost')}.</>,
    deleteAccount: 'Izbriši račun',
    deleteTitle: 'Izbrisati račun?',
    deleteText:
      'Brišu se tvoji recepti s fotografijama i poveznicama, tvoje preferencije i veze s aplikacijama. To se ne može poništiti. Kopije tvojih recepata koje su drugi spremili ostaju njihove.',
    deleteAlone: 'Brišu se i tvoje namirnice.',
    deleteShared: 'Namirnice ostaju ostalima u kućanstvu.',
    deleteAgain: 'Ako te u CEPI netko pozvao, za povratak ti treba nova pozivnica.',
    notDeleted: (why) => `Račun nije izbrisan: ${why}`,
  },

  start: {
    title: 'Još nema recepata',
    text: 'CEPI koristiš u razgovoru s AI asistentom. Recepti i namirnice koje dogovorite pojavljuju se ovdje.',
    connect: 'Poveži AI asistenta',
    isConnected: 'AI aplikacija je povezana.',
    inSettings: (link) => <>Upute su u {link('postavkama')}.</>,
    ask: 'Zatraži prve recepte',
    askText: 'Započni razgovor s AI asistentom i pošalji mu ovo, ili reci na svoj način:',
    message: 'Pitaj me što volim jesti, a onda predloži pet recepata i spremi u CEPI one koje odaberem.',
  },

  connecting: {
    add: 'U AI aplikaciji koju koristiš dodaj ovu adresu kao MCP poslužitelj, a zatim se prijavi u CEPI kad to zatraži. Neke ga aplikacije zovu konektor ili dodatak.',
    help: 'Upute za:',
    anyApp: 'Radi sa svakom aplikacijom koja podržava MCP, ali ne uvijek u svakom paketu.',
  },

  privacy: {
    page: 'Privatnost',
    lead: 'CEPI čuva ono što mu treba za rad i ne prati te: nema oglasa ni analitike i ništa se ne prodaje.',
    parts: [
      {
        title: 'Što CEPI čuva',
        lines: [
          'Od Googlea, kad se prijaviš: tvoje ime, e-adresu, profilnu sliku i Googleovu oznaku tvog računa. CEPI nikad ne dobiva tvoju lozinku.',
          'Ono što spremite ti i tvoj AI asistent: recepte i fotografije, preferencije, namirnice i što je kupljeno.',
          'Tko je u tvom kućanstvu, pozivnice koje šalješ, tko te pozvao u CEPI te koje aplikacije povežeš i kad su zadnji put korištene.',
          'Sve to služi samo tome da CEPI radi za tebe, dok imaš račun.',
        ],
      },
      {
        title: 'Tko to vidi',
        lines: [
          'Ljudi u tvom kućanstvu vide tvoje ime ili e-adresu, sliku, recepte i namirnice. Njihovi AI asistenti mogu čitati i tvoje preferencije.',
          'Tko ima poveznicu na recept, može ga čitati dok je ne isključiš.',
          'AI aplikacija koju povežeš čita ono što joj treba da ti pomogne, a kad prikazuje tvoje recepte, dobiva i male kopije fotografija. Što se tamo s time događa, ovisi o toj aplikaciji i njezinim pravilima privatnosti.',
          'Kad zatražiš generiranu fotografiju, recept se šalje Googleu, koji izrađuje sliku. Tvoje se ime ne šalje.',
          'Tko vodi ovaj CEPI, tehnički može pristupiti onome što je na njegovom poslužitelju.',
        ],
      },
      {
        title: 'U tvom pregledniku',
        lines: [
          'Kolačići koji CEPI-ju trebaju: jedan čuva tvoju prijavu do 30 dana, jedan postoji samo tijekom prijave, a jedan pamti jezik.',
          'Kvačice na namirnicama čekaju u pregledniku dok se ne pošalju.',
          'Profilne slike učitavaju se s Googlea.',
          'Radi zaštite od zlouporabe CEPI broji prijave po internetskoj adresi, najdulje sat vremena i samo u memoriji. Zapisi o greškama na poslužitelju mogu neko vrijeme sadržavati adresu.',
        ],
      },
    ],
    rights: 'Tvoji su podaci tvoji',
    rightsText:
      'Recepte i preferencije možeš ispraviti u aplikaciji, a račun sa svime u njemu odmah izbrisati u postavkama. Možeš zatražiti i kopiju svojih podataka te se obratiti tijelu za zaštitu podataka.',
    write: (email) => <>Za pitanja ili kopiju svojih podataka piši na {email}.</>,
    ask: 'Za pitanja ili kopiju svojih podataka obrati se onome tko vodi ovaj CEPI.',
  },

  connect: {
    page: 'Poveži aplikaciju',
    nameless: 'Aplikacija bez imena',
    couldntLoad: (why) => `Stranica se ne može učitati. ${why}`,
    tooOld: 'Ovaj zahtjev više ne vrijedi',
    tooOldText: 'Vrati se u aplikaciju iz koje dolaziš i ponovno pokreni povezivanje.',
    allowed: (app) => `${app} ima dopuštenje`,
    notConnected: 'Nije povezano',
    sentBack: (link) => <>Vraćamo te u aplikaciju. Ako se ništa ne dogodi, {link('nastavi ovdje')}.</>,
    question: (app) => `Dopustiti da „${app}” koristi tvoj CEPI?`,
    ableTo: 'Aplikacija će moći:',
    abilities: [
      'čitati, dodavati i mijenjati tvoje recepte',
      'čitati i mijenjati tvoje preferencije: što voliš i kako kuhaš',
      'čitati i mijenjati namirnice tvog kućanstva',
      'čitati recepte i preferencije svih u tvom kućanstvu',
    ],
    unable: 'Ne može brisati recepte. Vezu možeš prekinuti kad god želiš u Postavkama.',
    account: 'Tvoj račun',
    returnsTo: 'Nakon toga vraćaš se na',
    thisComputer: '(aplikacija na ovom računalu)',
    warning: (app, onThisComputer) =>
      `Svaka se aplikacija može predstaviti kao „${app}”. Dopusti samo ako je upravo povezuješ${
        onThisComputer ? ' na ovom računalu.' : ' i poznaješ ovu adresu.'
      }`,
    allow: 'Dopusti',
  },

  form: {
    title: 'Uredi recept',
    notYours: 'Među tvojim receptima nema recepta na ovoj adresi.',
    name: 'Naziv',
    description: 'Opis',
    language: 'Jezik recepta',
    servings: 'Porcije',
    prep: 'Priprema (min)',
    cook: 'Kuhanje (min)',
    goodFor: 'Za koji obrok',
    photo: 'Fotografija',
    replacePhoto: 'Zamijeni fotografiju',
    addPhoto: 'Dodaj fotografiju',
    removePhoto: 'Ukloni fotografiju',
    photoBeingMade: 'Fotografija se izrađuje. Pojavit će se na stranici recepta.',
    saveAndGenerate: 'Spremi i izradi fotografiju',
    addGroup: 'Dodaj skupinu',
    noGroup: 'Sastojci bez skupine',
    group: (heading) => (heading ? `Skupina: ${heading}` : 'Skupina'),
    groupHeading: 'Naslov skupine',
    groupExample: 'Za umak',
    removeHeading: 'Ukloni naslov',
    addIngredient: 'Dodaj sastojak',
    ingredientLabel: (n) => `Sastojak ${n}`,
    item: 'Namirnica',
    extra: 'Dodatak',
    extraExample: 'veliki, na kockice',
    isOptional: 'Po želji',
    ingredient: (n) => `sastojak ${n}`,
    groupNamed: (heading) => (heading ? `skupina ${heading}` : 'ova skupina'),
    moveUp: (what) => `Pomakni gore: ${what}`,
    moveDown: (what) => `Pomakni dolje: ${what}`,
    removeIt: (what) => `Ukloni: ${what}`,
    step: { label: (n) => `${n}. korak`, one: (n) => `${n}. korak`, add: 'Dodaj korak' },
    note: { label: (n) => `${n}. bilješka`, one: (n) => `${n}. bilješka`, add: 'Dodaj bilješku' },
    nutrition: 'Nutritivne vrijednosti po porciji',
    nutritionHint: 'Procjena: sve četiri vrijednosti ili nijedna.',
    stillRight: 'Ove vrijednosti i dalje vrijede',
    notSavedYet: 'Još nije spremljeno: neka polja treba ispraviti.',
    notSavedSignedOut: 'Nije spremljeno: tvoja prijava je istekla. Sve što piše u poljima ostaje sačuvano.',
    notSavedGone: 'Nije spremljeno: ovaj recept više ne postoji. Možda je izbrisan u drugoj kartici.',
    notSaved: (why) => `Nije spremljeno. ${why}`,
    photoNotSaved: (why) => `Recept je spremljen, ali promjena fotografije nije. ${why}`.trim(),
    photoNotStarted: (why) => `Recept je spremljen, ali izrada fotografije nije započela. ${why}`,
    signInAgain: (link) => <>{link('Ponovno se prijavi u drugoj kartici')}, a zatim se vrati ovamo i spremi.</>,
  },
  fieldProblems: {
    missing: 'Ispuni ovo polje.',
    tooLong: (max) => `Predugo: najveći broj znakova je ${max}.`,
    wholeNumber: 'Upiši cijeli broj.',
    number: 'Upiši broj, na primjer 200, 0,5, ½, 1 1/2 ili 2–3.',
    atMost: (max) => `Najviše ${max}.`,
    atLeast: (min) => `Najmanje ${min}.`,
    amountMissing: 'Dodaj količinu ili ukloni jedinicu.',
    notPositive: 'Mora biti više od 0.',
    rangeReversed: 'Drugi broj mora biti veći od prvog.',
    unitMissing: 'Odaberi jedinicu; za ono što se broji odaberi „kom”.',
    emptyGroup: 'Dodaj sastojak ili ukloni naslov.',
    noIngredients: 'Dodaj barem jedan sastojak.',
    noSteps: 'Dodaj barem jedan korak.',
    tooMany: (max) => `Previše: može ih biti najviše ${max}.`,
    tooManyLines: (max) => `Previše sastojaka: može ih biti najviše ${max}.`,
    recipeTooLong: 'Recept je predugačak. Skrati ga.',
    badCharacter: 'Ovdje je znak koji se ne može spremiti. Upiši tekst ponovno.',
    other: 'Ovo treba ispraviti.',
  },
}
