"""The shop sections of common items by their Croatian names (`sections` has the English ones).

Names are compared by the stems of their words, without accents, so that the table needs each only
once: "crveni luk", "crvena jabuka", "jabuke" and "cesnjak" are all found.
"""

import re
from typing import Literal

from cepi_api.language import plain

Section = Literal[
    "produce",
    "meat and fish",
    "dairy and eggs",
    "bakery",
    "pasta, rice and baking",
    "tins and jars",
    "oils, sauces and spices",
    "snacks and sweets",
    "drinks",
    "frozen",
    "household",
    "personal care",
    "baby and pets",
    "other",
]

_ITEMS: dict[Section, str] = {
    "produce": """
        ananas, artičoka, avokado, banana, batat, bijeli luk, blitva, borovnica, bosiljak, breskva,
        brokula, bundeva, buča, celer, cherry rajčica, cikla, crvena paprika, crveni kupus,
        cvjetača, češnjak, čili papričica, dinja, dunja, đumbir, endivija, feferon, grejp, grožđe,
        gljiva, jabuka, jagoda, kelj, kelj pupčar, kiwi, kivi, klementina, komorač, kopar, koraba,
        korijander, korijen celera, krastavac, krumpir, kruška, kupina, kupus, lisnati kelj, limeta,
        limun, limunov sok, limunska trava, lubenica, luk, luk vlasac, ljutika, ljuta papričica,
        malina, mandarina, mango, marelica, matovilac, menta, metvica, mahuna, mladi luk, mrkva,
        naranča, nar, nektarina, papričica, paprike, paradajz, pastrnjak, patlidžan, peršin,
        poriluk, povrće, prokulica, puterica, radič, rajčica, repa, rikola, romanesco, rotkva,
        rotkvica, ružmarin, salata, smokva, sok od limuna, sok od limete, svježa paprika, svježi
        đumbir, svježe začinsko bilje, šampinjon, šljiva, šparoga, špinat, timijan, tikva, tikvica,
        trešnja, višnja, vlasac, voće, začinsko bilje, zelena paprika, zelena salata, žuta paprika,
        paprika babura, paprika rog, kukuruz u klipu, kadulja, majčina dušica, hren
    """,
    "meat and fish": """
        bakalar, batak, bijela riba, biftek, brancin, bubrežnjak, čevap, čevapčić, dagnja, dimljeni
        losos, faširano meso, file, filet, file lososa, file tune, govedina, hobotnica, hrenovka,
        inćun, janjetina, junetina, kare, kobasica, komarča, kotlet, kozica, kulen, lignja, losos,
        lungić, meso, mljeveno meso, morski plodovi, mortadela, odrezak, orada, oslić, pančeta,
        panceta, pastrva, patka, pileća prsa, pileći zabatak, piletina, plod mora, pljeskavica,
        pršut, prsa, puretina, puretina prsa, purica, rak, ramstek, rebro, rebarce, riba, salama,
        sipa, skuša, slanina, srdela, svinjetina, škamp, školjka, škarpina, šnicla, šunka, teletina,
        tuna odrezak, vratina, zabatak, zec, krilce, odrezak tune, špek, buncek, čvarak, jetrica
    """,
    "dairy and eggs": """
        bjelanjak, edamer, feta, gauda, grčki jogurt, jaje, jogurt, kajmak, kefir, kiselo vrhnje,
        kozji sir, kuhani sir, margarin, maskarpone, maslac, mileram, mlaćenica, mlijeko, mocarela,
        mozzarella, parmezan, pecorino, puding, ribanac, ribani sir, rikota, sir, sirni namaz,
        sirutka, skuta, skyr, svježi sir, tofu, trapist, vrhnje, vrhnje za kuhanje, vrhnje za šlag,
        žumanjak, puter, bademovo mlijeko, zobeno mlijeko, sojino mlijeko, rižino mlijeko
    """,
    "bakery": """
        baget, burek, kifla, kroasan, kruh, lepinja, pecivo, pita, pogača, pogačica, pecivo za
        burger, pecivo za hamburger, somun, tortilja, tost, kruh za tost, žemlja, štrudla, krafna
    """,
    "pasta, rice and baking": """
        brašno, bulgur, čokolada za kuhanje, ekstrakt vanilije, gris, griz, heljda, instant kvasac,
        ječam, kakao, kaša, kora za lazanje, kora za pitu, krušna mrvica, krupica, kukuruzna
        krupica, kukuruzno brašno, kus kus, kuskus, kvasac, kvinoja, lazanje, leća, lisnato tijesto,
        makaron, mrvica, muesli, müsli, njok, palenta, prašak za pecivo, prezla, pšenica, pahuljica,
        rezanac, riža, soda bikarbona, škrob, škrobno brašno, gustin, špageti, svježi kvasac, šećer,
        šećer u prahu, vanilin šećer, tijesto, tjestenina, vanilija, vanilijin šećer, zob, zobena
        pahuljica, želatina, proso, orzo, vučeno tijesto, suhi kvasac, granola
    """,
    "tins and jars": """
        ajvar, baby kukuruz, džem, fileti inćuna, grah, grašak, kapara, kikiriki maslac, kokosovo
        mlijeko, kokosovo vrhnje, koncentrat rajčice, konzerva, krastavčić, kukuruz, kukuruz
        šećerac, marmelada, maslac od kikirikija, maslac od badema, maslina, med, passata, pasirana
        rajčica, pašta od rajčice, pekmez, pelat, sardina, slanutak, sušena rajčica, suha rajčica,
        šalša, tahini, temeljac, tuna, umak od rajčice, pire od rajčice, pašteta, sok od rajčice,
        kiseli luk, grah u konzervi, namaz od slanutka
    """,
    "oils, sauces and spices": """
        aceto balsamico, balzamični ocat, bijeli papar, cimet, crni papar, curry, čili, čili u
        prahu, češnjak u prahu, đumbir u prahu, luk u prahu, indijski oraščić, javorov sirup,
        kajenski papar, kardamom, kari, kečap, kim, klinčić, kocka za juhu, juha u kocki, kumin,
        kurkuma, list lovora, lovor, lovorov list, majoneza, maslinovo ulje, mažuran, muškatni
        oraščić, ocat, origano, papar, paprika u prahu,
        paprika dimljena, paprika ljuta, paprika mljevena, paprika slatka, pesto, sirup, senf,
        sezamovo ulje, soja sos, soja umak, sojin umak, sol, sos, šafran, ulje, umak, vegeta, začin,
        zvjezdasti anis, miso pasta, curry pasta, crvena curry pasta, kokosovo ulje, tabasco, mirin
    """,
    "snacks and sweets": """
        badem, bombon, brusnica, čips, čokolada, čokoladica, grickalica, grožđica, indijski orah,
        keks, kikiriki, kokice, kokosovo brašno, kreker, kolač, kolačić, lan, lješnjak, napolitanka,
        orah, orašasti plod, pistacija, pistacio, pinjol, sezam, sjemenka, sjeme, slanac, štapić,
        suha smokva, suha šljiva, suha marelica, suho grožđe, suho voće, sušeno voće, datulja, vafl,
        žvakaća guma, chia sjemenke, lanene sjemenke, bučine sjemenke, sjemenka bundeve
    """,
    "drinks": """
        bijelo vino, čaj, crno vino, kava, limunada, mineralna voda, napitak, pivo, prošek, rakija,
        rum, sok, vino, voda, viski, votka, gemišt, gin, pjenušac, gazirani sok
    """,
    "frozen": "led, sladoled, smrznuta pizza, kocka leda, riblji štapić",
    "household": """
        aluminijska folija, baterija, deterdžent, folija, krpa, kuhinjski papir, maramica,
        omekšivač, papir za pečenje, papirnati ručnik, papirnate maramice, prozirna folija, salveta,
        spužva, spužvica, sredstvo za čišćenje, sredstvo za pranje, tablete za perilicu, toaletni
        papir, ubrus, vreća za smeće, vrećica za smeće, žarulja, wc papir, svijeća, šibica,
        izbjeljivač, prašak za rublje, prašak za pranje, sol za perilicu, kapsule za pranje, vrećica
        za led, vrećica za zamrzavanje, osvježivač
    """,
    "personal care": """
        balzam, balzam za kosu, balzam za usne, boja za kosu, britvica, brijač, četkica za zube,
        dezodorans, gel za brijanje, gel za kosu, gel za tuširanje, higijenski uložak, krema za
        brijanje, krema za lice, krema za ruke, krema za sunčanje, krema za tijelo, lak za kosu,
        losion, losion za tijelo, maska za kosu, mlijeko za sunčanje, mlijeko za tijelo, pasta za
        zube, pjena za brijanje, sapun, šampon, štapić za uši, tampon, tekući sapun, ulje za tijelo,
        uložak, vata, vlažna maramica, vodica za usta, zubna pasta, zubni konac, zubna četkica,
        dnevni uložak, krema, ulje za kosu
    """,
    "baby and pets": """
        dječja hrana, dječja kaša, dječja kašica, dječja krema, dječje mlijeko, dječji šampon,
        dječje ulje, dječja maramica, hrana za bebe, hrana za mačke, hrana za pse, hrana za ptice,
        hrana za ribice, kašica, kašica za bebe, krema za bebe, mlijeko za bebe, pelena, pijesak za
        mačke, maramice za bebe, šampon za bebe, ulje za bebe, poslastica za pse, poslastica za
        mačke, mačja hrana, pseća hrana, vlažne maramice za bebe
    """,
}
# "ulje od lana" is an oil: what comes before one of these words is the thing itself.
_PREPOSITIONS = {"od", "za", "s", "sa", "u", "iz", "na", "bez"}
_TINS = {"konzerv", "limenk", "limenc", "staklenk", "staklenc", "tegl"}

# Plurals and cases that the rules below don't lead back to the same stem.
_IRREGULAR = {"kare": "kare", "oras": "orah", "sirev": "sir", "cajev": "caj", "ps": "pas"}


def _stem(word: str) -> str:
    # "dj" is how "đ" is written without it.
    word = word.replace("dj", "d")
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if re.search(r"[^aeiou]ac$", word):
        word = f"{word[:-2]}c"  # krastavac, krastavci
    elif word.endswith("aci"):
        word = f"{word[:-2]}k"  # lješnjak, lješnjaci
    elif len(word) > 5 and word.endswith(("ovi", "evi")):
        word = word[:-3]  # lukovi
    elif len(word) > 3 or word == "psi":
        word = re.sub(r"[aeiou]$", "", word)
    return _IRREGULAR.get(word, word)


def _stems(name: str) -> list[str]:
    return [w if w in _PREPOSITIONS else _stem(w) for w in plain(name).split()]


_TABLE: dict[str, Section] = {
    " ".join(_stems(name)): section
    for section, names in _ITEMS.items()
    for name in names.split(",")
}


def surely(name: str) -> Section | None:
    """By the whole name, or by words that make it Croatian: "tuna u konzervi", "smrznuti mango"."""
    words = _stems(name)
    if found := _TABLE.get(" ".join(words)):
        return found
    if len(words) > 1 and (_beginning(words) or _preposition(words)):
        return by_parts(name)
    return None


def by_parts(name: str) -> Section | None:
    words = _stems(name)
    found = _thing(words)
    if len(words) < 2:
        return found
    if _TABLE.get(" ".join(words)) is None:
        tinned = any(
            a in ("u", "iz") and b in _TINS for a, b in zip(words[1:], words[2:], strict=False)
        )
        if tinned and found in (None, "produce", "meat and fish"):
            return "tins and jars"
        beginning = _beginning(words)
        if beginning in ("frozen", "tins and jars"):
            return beginning
        if beginning == "pickled" and found == "produce":
            return "tins and jars"
        if beginning == "ground" and found in (None, "produce"):
            return "oils, sauces and spices"
        if beginning == "dried" and found in (None, "produce"):
            return "oils, sauces and spices"
    return found


_BEGINNINGS = {
    "smrznut": "frozen",
    "zamrznut": "frozen",
    "konzerviran": "tins and jars",
    "mariniran": "pickled",
    "kisel": "pickled",
    "ukiseljen": "pickled",
    "mljeven": "ground",
    "susen": "dried",
    "suh": "dried",
}


def _beginning(words: list[str]) -> str | None:
    first = words[1] if words[0] == "dubok" and len(words) > 2 else words[0]
    return _BEGINNINGS.get(first)


def _preposition(words: list[str]) -> int | None:
    """Where the first one is, when something comes before it."""
    return next((n for n, word in enumerate(words) if n and word in _PREPOSITIONS), None)


def _thing(words: list[str]) -> Section | None:
    """By the longest part of the name that is in the table and has its main word: the last one
    ("domaći kruh"), or the one before a preposition ("ulje od lana"). Else by how it starts ("sir
    trapist")."""
    head_end = _preposition(words) or len(words)
    parts = [
        (start, end) for end in range(len(words), head_end - 1, -1) for start in range(head_end)
    ]
    parts += [(0, end) for end in range(head_end - 1, 0, -1)]
    return next(
        (found for start, end in parts if (found := _TABLE.get(" ".join(words[start:end])))), None
    )
