"""Which shop section an item is found in: a small table of common items; the rest is "other".

Names are in English or Croatian (`sections_hr`), and don't say in which. A section that a household
chose for an item comes before it (`groceries`). See docs/plans/shopping-list.md and languages.md.
"""

from typing import get_args

from cepi_api import sections_hr
from cepi_api.language import Language
from cepi_api.sections_hr import Section

# In the order of a walk through the shop.
SECTIONS: tuple[Section, ...] = get_args(Section)

# A name counts by its longest ending that is here: "red onion" is an "onion", and "onion powder" is
# a "powder".
_ITEMS: dict[Section, str] = {
    "produce": """
        apple, apricot, artichoke, arugula, asparagus, aubergine, avocado, banana, basil, bean
        sprout, beet, beetroot, bell pepper, berry, blackberry, blueberry, bok choy, broccoli,
        brussels sprout, cabbage, carrot, cauliflower, celeriac, celery, chard, cherry, cherry
        tomato, chili pepper, chilli pepper, chive, cilantro, clementine, coriander, corn on the
        cob, courgette, cucumber, date, dill, eggplant, endive, fennel, fig, fresh chili, fresh
        ginger, garlic, ginger, grape, grapefruit, green bean, herb, jalapeño, kale, kiwi, kohlrabi,
        leek, lemon, lemongrass, lettuce, lime, mandarin, mango, melon, mint, mushroom, nectarine,
        onion, orange, pak choi, parsley, parsnip, peach, pear, pineapple, plum, pomegranate,
        potato, pumpkin, radicchio, radish, raspberry, red pepper, green pepper, yellow pepper,
        rocket, rosemary, sage, salad, scallion, shallot, spinach, spring onion, sprout, squash,
        strawberry, sweet potato, swiss chard, thyme, tomato, turnip, watermelon, zucchini
    """,
    "meat and fish": """
        anchovy fillet, bacon, beef, burger, chicken, chicken breast, chicken leg, chicken thigh,
        chicken wing, chop, chorizo, clam, cod, crab, duck, fillet, fish, fish fillet, ground beef,
        ground meat, ground pork, hake, ham, lamb, mackerel, meat, meatball, mince, minced meat,
        mussel, octopus, pancetta, pork, prawn, prosciutto, rib, salami, salmon, sausage, scallop,
        sea bass, sea bream, seafood, shrimp, sirloin, sole, squid, steak, tenderloin, trout, tuna
        steak, turkey, turkey breast, veal
    """,
    "dairy and eggs": """
        butter, buttermilk, cheddar, cheese, cooking cream, cottage cheese, cream, cream cheese,
        creme fraiche, crème fraîche, egg, egg white, egg yolk, feta, goat cheese, gorgonzola,
        gouda, greek yogurt, halloumi, heavy cream, kefir, margarine, mascarpone, milk, mozzarella,
        parmesan, pecorino, quark, ricotta, skyr, sour cream, tofu, whipping cream, yoghurt, yogurt
    """,
    "bakery": """
        bagel, baguette, bread, brioche, bun, burger bun, ciabatta, croissant, flatbread, focaccia,
        naan, pita, pita bread, roll, sourdough, toast, tortilla, wrap
    """,
    "pasta, rice and baking": """
        baking powder, baking soda, barley, breadcrumb, brown sugar, buckwheat, bulgur, cocoa, cocoa
        powder, cornflour, cornmeal, cornstarch, couscous, dry yeast, farfalle, farro, flour,
        fusilli, gelatin, gnocchi, granola, icing sugar, lasagne sheet, lasagna sheet, lentil,
        linguine, macaroni, millet, muesli, noodle, oat, orzo, panko, pasta, penne, polenta,
        powdered sugar, puff pastry, quinoa, rice, rigatoni, rolled oat, semolina, spaghetti,
        tagliatelle, vanilla extract, vanilla sugar, yeast
    """,
    "tins and jars": """
        anchovy, bean, black bean, butter bean, caper, chickpea, coconut cream, coconut milk, corn,
        gherkin, honey, jam, kidney bean, olive, passata, pea, peanut butter, pickle, preserved
        lemon, roasted pepper, sardine, sauerkraut, stock, broth, sun-dried tomato, sweetcorn,
        tahini, tomato paste, tomato puree, tomato sauce, tuna, white bean
    """,
    "oils, sauces and spices": """
        balsamic glaze, bay leaf, black pepper, bouillon, bouillon cube, cardamom, cayenne, cayenne
        pepper, chili flake, chilli flake, chili oil, cinnamon, clove, cumin, curry, curry paste,
        fish sauce, garlic powder, ground coriander, ground ginger, harissa, hot sauce, ketchup,
        maple syrup, mayonnaise, mirin, miso, mustard, nutmeg, oil, oregano, paprika, pepper, pesto,
        powder, red pepper flake, saffron, salt, sauce, seasoning, sesame oil, soy sauce, spice,
        sriracha, star anise, stock cube, syrup, turmeric, vinegar
    """,
    "snacks and sweets": """
        almond, biscuit, candy, cashew, chia seed, chip, chocolate, coconut flake, cookie, cracker,
        crisp, dark chocolate, dried fruit, flaxseed, hazelnut, nut, peanut, pecan, pine nut,
        pistachio, popcorn, pumpkin seed, raisin, seed, sesame seed, sunflower seed, walnut
    """,
    "drinks": """
        beer, coffee, cola, juice, lemonade, mineral water, red wine, sparkling water, tea, water,
        white wine, wine
    """,
    "frozen": "ice, ice cream, ice cube",
    "household": """
        aluminium foil, baking paper, battery, bin bag, cling film, detergent, dish soap, dishwasher
        tablet, fabric conditioner, kitchen roll, laundry detergent, laundry soap, light bulb,
        napkin, paper towel, parchment paper, sponge, tissue, toilet paper, trash bag
    """,
    "personal care": """
        body lotion, body wash, conditioner, cotton bud, cotton pad, cotton swab, dental floss,
        deodorant, face cream, face wash, floss, hair dye, hair gel, hairspray, hand cream, hand
        wash, lip balm, mouthwash, panty liner, razor, razor blade, sanitary pad, sanitary towel,
        shampoo, shaving cream, shaving foam, shaving gel, shower gel, soap, sun cream, sunscreen,
        tampon, toothbrush, toothpaste, wet wipe
    """,
    "baby and pets": """
        baby cereal, baby cream, baby food, baby formula, baby milk, baby oil, baby shampoo, baby
        wipe, bird food, bird seed, cat food, diaper, dog food, fish food, infant formula, kitten
        food, nappy, nappy cream, pet food, puppy food
    """,
}
# What an item starts with decides before its ending does.
_BEGINNINGS: dict[str, Section] = {
    "frozen": "frozen",
    "canned": "tins and jars",
    "tinned": "tins and jars",
    "pickled": "tins and jars",
    "dried": "oils, sauces and spices",
    "ground": "oils, sauces and spices",
    "cat": "baby and pets",
    "dog": "baby and pets",
}
_EXCEPTIONS: dict[str, Section] = {
    "lemon juice": "produce",
    "lime juice": "produce",
    "orange juice": "drinks",
    "dried fruit": "snacks and sweets",
    "dried pasta": "pasta, rice and baking",
    "frozen pizza": "frozen",
}

_TABLE: dict[str, Section] = {
    " ".join(name.split()): section
    for section, names in _ITEMS.items()
    for name in names.split(",")
}


def _singular(word: str) -> list[str]:
    """The word as it is, and what it may be the plural of."""
    forms = [word]
    if word.endswith("ies"):
        forms.append(f"{word[:-3]}y")
    if word.endswith("es"):
        forms.append(word[:-2])
    if word.endswith("s"):
        forms.append(word[:-1])
    return forms


def _look_up(name: str) -> Section | None:
    start, _, last = name.rpartition(" ")
    for form in _singular(last):
        if found := _TABLE.get(f"{start} {form}".strip()):
            return found
    return None


# What alone is something else in Croatian than in English. Any other name says enough by itself:
# "crvena paprika" is a vegetable and "mljevena paprika" the spice, whoever reads it.
_IN_CROATIAN: dict[str, Section] = {"paprika": "produce"}


def section_of(name: str, language: Language) -> Section:
    """Where most shops have it, as far as the tables know. `language` is that of whoever asks: a
    name doesn't say its own."""
    if language == "hr" and name in _IN_CROATIAN:
        return _IN_CROATIAN[name]
    # A whole name says more than a part of one, in either language.
    return (
        _EXCEPTIONS.get(name)
        or _look_up(name)
        or sections_hr.surely(name)
        or _by_parts(name)
        or sections_hr.by_parts(name)
        or "other"
    )


def _by_parts(name: str) -> Section | None:
    words = name.split()
    # "ground beef patty" is meat all the same.
    endings = [found for n in range(1, len(words)) if (found := _look_up(" ".join(words[n:])))]
    ending = endings[0] if endings else None
    beginning = _BEGINNINGS.get(words[0]) if len(words) > 1 else None
    if beginning and not (words[0] == "ground" and ending == "meat and fish"):
        return beginning
    return ending
