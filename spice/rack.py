"""The spice registry: what we own, how each one behaves, and where it sits.

The jars themselves are data, in `data/rack.toml` (gitignored) or, without one, in
`rack.example.toml` beside this file. That file is the ONLY place a spice's name,
handling rule or default shelf position is written down. The prompt builder reads
it through here, the response validator resolves model output against it, and the
frontend renders the rack from it — nothing re-declares a spice name in TypeScript
or in a prompt string.

`DEFAULT_LAYOUT` is a seed only. The live layout is in the database (see `db.py`),
because the whole point of the app is that the rack gets re-shelved as we learn
what actually gets used.

Ordering principle for the example's layout: **row 1 is what you reach for without
looking**, and frequency drops as you go down. On top of that the left rack is
the savoury foundation (aromatics, blends, alliums) and the right rack is heat
and finishing — so a recipe that says "garlic powder then cayenne" is a left-hand
grab followed by a right-hand grab. Both racks are 4 rows of 7.
"""

from __future__ import annotations

import re
import tomllib
from typing import NamedTuple

from . import config

# ── how a spice behaves ──────────────────────────────────────────────────────
# `stage` is the default moment a spice should enter the pan. The model is
# allowed to override it with a reason, but this is what it is told to assume,
# and it is what stops the classic failures: garam masala boiled for 40 minutes
# until it tastes like dust, kasuri methi added early and turning bitter, urfa
# toasted until its oil goes acrid.
# CHRONOLOGICAL, and that is now load-bearing: schema.group_blend sorts the
# blend into bowls by this order, so a stage in the wrong place here puts a
# spice in the wrong bowl on the cook's counter. `temper` used to sit after
# `bloom` even though tempering is the first thing that happens in the pan.
STAGES = (
    'marinade',        # goes on the raw protein, hours ahead
    'dry_rub',         # goes on the surface before searing (salt-safe only)
    'temper',          # whole seeds popped in bare hot fat, before anything else
    'bloom',           # ground spice into fat for 30-60s to open up
    'early',           # in with the aromatics, tolerates long heat
    'mid',             # after the sear, once the pan has come down
    'last_five',       # final 5 minutes, volatile aromatics
    'off_heat',        # stirred in after the pan leaves the burner
    'garnish',         # sprinkled on the plate
)

FORMS = ('ground', 'whole', 'seed', 'flake', 'blend', 'herb', 'oil_cured',
         'ingredient', 'sauce', 'paste', 'oil')


class Spice(NamedTuple):
    key: str            # stable id, never shown to the user
    name: str           # canonical display name
    aka: tuple          # aliases the model (or a recipe) might use instead
    form: str
    stage: str          # default entry point in the cook
    burns: bool         # scorches in a hot dry pan — must go in after the sear
    heat: int           # 0-10 perceived heat; 0 for everything non-chile
    color: str          # jar contents colour, for the rack visual
    note: str           # the handling rule, verbatim into the prompt when used
    # Grams of salt a tablespoon of this carries, for anything that is seasoned
    # before it reaches the kitchen. The salt baseline is measured to a tenth of
    # a gram and then a tablespoon of soy sauce adds a third of a pound of meat's
    # entire budget without appearing anywhere in the salt figure. Written here
    # so the deduction is a number the prompt can print rather than a habit the
    # model has to remember. 0 means "adds no salt", which is most of the rack.
    salt_per_tbsp: float = 0.0

    @property
    def is_chile(self) -> bool:
        return self.heat > 0


# Every shelf is drawn. The freezer holds one bag, so it renders as a single jar
# in a corner rather than as a separate kind of thing — a list beside a picture
# was more machinery than one item deserved, and it made the freezer look like a
# different category of storage instead of just a smaller shelf.
RACKS = ('left', 'right', 'stove', 'fridge', 'freezer')


# ── reading the file ─────────────────────────────────────────────────────────

_REQUIRED = {'key': str, 'name': str, 'form': str, 'stage': str, 'color': str, 'note': str}
_OPTIONAL = {'aka': list, 'burns': bool, 'heat': int, 'salt_per_tbsp': (int, float)}


def _jar(entry: dict, seen: set) -> Spice:
    """One entry as a Spice. A typo has to stop here: a misspelt `salt_per_tbsp`
    would otherwise count as no salt, and season the dish twice."""
    label = f"jar {entry.get('key') or entry.get('name') or '(no key)'}"
    unknown = sorted(set(entry) - set(_REQUIRED) - set(_OPTIONAL))
    if unknown:
        raise ValueError(f'{label}: unknown field {unknown}')
    missing = [f for f in _REQUIRED if not entry.get(f)]
    if missing:
        raise ValueError(f'{label}: missing {missing}')
    wrong = [f for f, kind in {**_REQUIRED, **_OPTIONAL}.items()
             if f in entry and not isinstance(entry[f], kind)]
    if wrong:
        raise ValueError(f'{label}: wrong kind of value for {wrong}')
    if entry['stage'] not in STAGES:
        raise ValueError(f"{label}: stage {entry['stage']!r} is not one of {STAGES}")
    if entry['form'] not in FORMS:
        raise ValueError(f"{label}: form {entry['form']!r} is not one of {FORMS}")
    if entry['key'] in seen:
        raise ValueError(f'{label}: two jars have this key')
    seen.add(entry['key'])
    return Spice(key=entry['key'], name=entry['name'], aka=tuple(entry.get('aka', ())),
                 form=entry['form'], stage=entry['stage'], burns=entry.get('burns', False),
                 heat=entry.get('heat', 0), color=entry['color'],
                 note=' '.join(entry['note'].split()),
                 salt_per_tbsp=entry.get('salt_per_tbsp', 0.0))


def _read(path) -> dict:
    # utf-8-sig: Notepad and PowerShell 5.1 can save a byte-order mark, which TOML rejects.
    data = tomllib.loads(path.read_text(encoding='utf-8-sig'))
    needed = {'taste', 'heat_dial', 'shelf_names', 'layout'}
    if needed - set(data):
        raise ValueError(f'missing from the rack file: {sorted(needed - set(data))}')
    unknown = set(data) - needed - {'spice', 'stove', 'fridge', 'staple'}
    if unknown:
        raise ValueError(f'unknown name in the rack file: {sorted(unknown)}')
    for table in ('shelf_names', 'layout'):
        if set(data[table]) != set(RACKS):
            raise ValueError(f'[{table}] must have exactly these shelves: {RACKS}')
    seen = set()
    for table in ('spice', 'stove', 'fridge'):
        data[table] = tuple(_jar(entry, seen) for entry in data.get(table, ()))
    return data


_FILE = _read(config.RACK_FILE if config.RACK_FILE.is_file() else config.RACK_EXAMPLE)

SPICES: tuple = _FILE['spice']
STOVE: tuple = _FILE['stove']       # above the stove: big containers, reached for on every dish
FRIDGE: tuple = _FILE['fridge']     # bottles and tubs, most of them salt in solution
# Always in the house and not jars: (name, note), straight into the prompt.
STAPLES = tuple((s['name'], ' '.join(s['note'].split())) for s in _FILE.get('staple', ()))
HEAT_DIAL = tuple(_FILE['heat_dial'])           # the jars the card's heat dial may move
RACK_LABELS = _FILE['shelf_names']
DEFAULT_LAYOUT = {shelf: tuple(tuple(row) for row in _FILE['layout'][shelf]) for shelf in RACKS}
TASTE = _FILE['taste'].strip()                  # what the cook likes, for the prompt


SPICE_BY_KEY = {s.key: s for s in SPICES}

# Every string that should resolve to a spice, lowercased. Built once so
# validating a model response is a dict lookup rather than a fuzzy search.
_ALIAS_INDEX = {}
for _s in SPICES:
    _ALIAS_INDEX[_s.name.lower()] = _s.key
    _ALIAS_INDEX[_s.key.replace('_', ' ')] = _s.key
    for _alias in _s.aka:
        _ALIAS_INDEX[_alias.lower()] = _s.key


STOVE_BY_KEY = {s.key: s for s in STOVE}
FRIDGE_BY_KEY = {s.key: s for s in FRIDGE}
for _s in STOVE + FRIDGE:
    _ALIAS_INDEX.setdefault(_s.name.lower(), _s.key)
    _ALIAS_INDEX.setdefault(_s.key.replace('_', ' '), _s.key)
    for _alias in _s.aka:
        _ALIAS_INDEX.setdefault(_alias.lower(), _s.key)

ALL_BY_KEY = {**SPICE_BY_KEY, **STOVE_BY_KEY, **FRIDGE_BY_KEY}

# Everything that arrives already salted, with how much. Read by the prompt so
# the deduction is printed rather than remembered.
PRE_SALTED = tuple(s for s in ALL_BY_KEY.values() if s.salt_per_tbsp)


# Fresh and bottled chiles from the shopping list, which the dial also moves.
# Matched on the item name; "sweet chili sauce" and "chili powder" are not heat.
FRESH_CHILE = re.compile(
    r'\b(?:jalape[nñ]os?|serranos?|habaneros?|scotch bonnets?|bird\'?s?[- ]eye|'
    r'fresnos?|thai (?:red |green )?chil(?:e|i|li)e?s?|'
    r'(?:fresh |green |red |dried |whole )chil(?:e|i|li)e?s?(?! (?:powder|flakes))|'
    r'chil(?:e|i|li) oil|sriracha|sambal(?: oelek)?|hot sauce)\b', re.I)


def is_fresh_chile(item: str) -> bool:
    name = str(item or '')
    return bool(FRESH_CHILE.search(name)) and not re.search(r'\bsweet\b', name, re.I)


# Frequency rows, and they only mean anything on the two wall racks — those are
# the shelves sorted by how often a hand goes to them. Everywhere else the rows
# group by kind, so numbering them Daily/Weekly would be a lie about the shelf.
ROW_LABELS = ('Daily', 'Weekly', 'Regular', 'Rare')


# Phrases that must NEVER auto-resolve, because they name different chiles to
# different cooks and the app cannot tell which was meant. "Red chili powder" is
# ground cayenne in one kitchen (heat 8) and Kashmiri in another (heat 2) -- a
# four-fold error -- and containment would otherwise hand it to the American
# "Chili Powder" BLEND, quietly adding cumin and oregano to an Indian dish.
# Better to surface it and make the recipe name a chile.
AMBIGUOUS = frozenset({
    'red chili powder', 'red chilli powder', 'red pepper', 'red pepper powder',
    'ground red pepper', 'chile', 'chili', 'chilli',
})


def resolve(name: str):
    """Map whatever the model called a spice onto a registry entry, or None.

    Deliberately forgiving — the model will write "ground cumin" or "Kashmiri
    chilli" or "chili flakes" and every one of those has to land on a jar, because
    a spice that does not resolve is a spice the rack visual cannot point at.
    """
    if not name:
        return None
    probe = ' '.join(str(name).lower().replace('-', ' ').split())

    # "fresh ginger" is not the dried ginger in the jar, and "fresh garlic" is
    # not garlic powder — the registry says so in as many words. Anything called
    # fresh belongs on the shopping list, so refuse to place it on the rack.
    # ("freshly ground black pepper" survives: that is a different word.)
    if 'fresh' in probe.split():
        return None

    if probe in AMBIGUOUS:
        return None

    hit = _ALIAS_INDEX.get(probe)
    if hit:
        return ALL_BY_KEY[hit]

    # Try again without parenthetical qualifiers: "silk chili (aleppo)".
    if '(' in probe:
        stripped = probe.split('(')[0].strip()
        hit = _ALIAS_INDEX.get(stripped)
        if hit:
            return ALL_BY_KEY[hit]

    # Last resort: a unique containment match, so "kashmiri chili powder" still
    # finds the Kashmiri jar.
    #
    # Deliberately narrow. A naive substring match resolves "truffle salt" and
    # "garlic salt" to the kosher salt on the stove shelf, which would put the
    # wrong jar on screen AND quietly drop a real shopping-list item — so short
    # single-word aliases ("salt", "jerk", "bbq") are excluded from this pass.
    # They can still match exactly; they just cannot swallow a longer phrase.
    def specific(text: str) -> bool:
        return ' ' in text or len(text) >= 6

    # Two directions, and they are not symmetric:
    #
    #   forward  (alias inside probe)  -- "kashmiri chili powder" contains the
    #            alias "kashmiri chili". The extra words are noise; fine.
    #   reverse  (probe inside alias)  -- only when the probe is a PREFIX of the
    #            alias, so "urfa" reaches "urfa biber". Words added AFTER a name
    #            elaborate it; words added BEFORE it specialise it, and a generic
    #            request must never be silently specialised. Without the prefix
    #            rule, a bare "chili powder" resolved to Ancho Chili purely
    #            because "ancho chili powder" was the longest string containing
    #            it -- lighting a specific jar for a request that named none.
    matches = [(len(text), key) for text, key in _ALIAS_INDEX.items()
               if specific(text) and (text in probe
                                      or (len(probe) >= 5 and text.startswith(probe)))]
    if not matches:
        return None

    # Longest alias wins rather than demanding a unique hit: "sichuan
    # peppercorns" matches both "sichuan peppercorn" and the bare "peppercorns"
    # on the black pepper jar, and the longer overlap is the right answer every
    # time. A genuine tie between two different jars stays unresolved.
    best = max(length for length, _ in matches)
    winners = {key for length, key in matches if length == best}
    if len(winners) == 1:
        return ALL_BY_KEY[winners.pop()]
    return None


def validate_default_layout() -> None:
    """Everything we own placed exactly once, every slot holding a real jar.

    Checked across ALL shelves together rather than per-shelf, because where a
    jar lives is data and has nothing to do with which tuple above it happens to
    be declared in. Zanzibar pepper is the case that proved it: a rack spice by
    nature, but it ships in a jar too tall for a rack slot, so it lives above the
    stove. Tying position to declaration made that a validation error instead of
    a fact about the kitchen.

    Called by the schema bootstrap. A typo here would silently drop a jar off the
    visual, which is the one bug this app cannot afford.
    """
    placed = [key for shelf in RACKS for row in DEFAULT_LAYOUT[shelf] for key in row]
    duplicates = {k for k in placed if placed.count(k) > 1}
    if duplicates:
        raise ValueError(f'jar placed twice in the default layout: {sorted(duplicates)}')
    missing = set(ALL_BY_KEY) - set(placed)
    if missing:
        raise ValueError(f'jar missing from the default layout: {sorted(missing)}')
    unknown = set(placed) - set(ALL_BY_KEY)
    if unknown:
        raise ValueError(f'unknown jar in the default layout: {sorted(unknown)}')
    stray = set(HEAT_DIAL) - set(ALL_BY_KEY)
    if stray:
        raise ValueError(f'unknown jar on the heat dial: {sorted(stray)}')


def wall_racks() -> tuple:
    """The shelves that get re-sorted by frequency. The stove shelf does not."""
    return ('left', 'right')
