"""Names of people who do not exist."""

from datetime import date, timedelta
from random import Random

FIRST = [
    "Abel",
    "Ada",
    "Amos",
    "Bella",
    "Bruno",
    "Cora",
    "Dario",
    "Della",
    "Edgar",
    "Elsa",
    "Felix",
    "Flora",
    "Gideon",
    "Greta",
    "Hugo",
    "Ida",
    "Jonas",
    "June",
    "Kurt",
    "Leona",
    "Milo",
    "Nadia",
    "Orson",
    "Pearl",
]
LAST = [
    "Ashby",
    "Birch",
    "Calder",
    "Drummond",
    "Eastman",
    "Farrow",
    "Gable",
    "Hollis",
    "Ingram",
    "Jarvis",
    "Kestrel",
    "Lockwood",
    "Marsh",
    "Norwood",
    "Oakley",
    "Pruitt",
]
NEEDS = ["", "", "", "Has a dog", "Prefers the evening", "Uses a wheelchair", "Speaks Spanish"]


def invent(count: int, chance: Random) -> list[tuple[str, date, str]]:
    """Different names, each with a birth date and what helps in the street."""
    names = [f"{first} {last}" for first in FIRST for last in LAST]
    oldest = date(1948, 1, 1)
    return [
        (name, oldest + timedelta(days=chance.randrange(20_000)), chance.choice(NEEDS))
        for name in chance.sample(names, count)
    ]
