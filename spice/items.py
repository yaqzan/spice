"""What a recipe is made of, as the cookbook lists it.

The model writes `protein` freehand ("Boneless, skinless chicken thighs",
"thin chicken breast cutlets", "Goat cubes"), so it is folded onto one item at
READ time: a correction here applies to every stored recipe, no migration.
"""

from __future__ import annotations

import re

from .slugs import slugify

# (slug, label, pattern). First match wins, so the narrower ones come first:
# ready-made meatballs are not ground beef.
ITEMS = (
    ('meatballs', 'Meatballs', r'meatball'),
    ('ground-beef', 'Ground beef', r'\b(ground|minced) beef|beef mince'),
    ('chicken-breast', 'Chicken breast', r'chicken (breast|cutlet)'),
    ('chicken-thighs', 'Chicken thighs', r'chicken (thigh|drumstick|leg)'),
    ('goat', 'Goat cubes', r'\bgoat\b'),
    ('pork-belly', 'Pork belly', r'\bbelly\b'),
    ('pork-ribs', 'Pork ribs', r'pork.*\bribs?\b'),
    ('beef-ribs', 'Beef ribs', r'(beef|short).*\bribs?\b'),
    ('steak', 'Steak', r'steak|flat iron'),
    ('shrimp', 'Shrimp', r'shrimp|prawn'),
)


def classify(protein: str, title: str = '') -> dict:
    """`{'slug', 'label'}` for one recipe. The title is only a fallback."""
    protein = (protein or '').strip()
    text = (protein or title or '').lower()
    for slug, label, pattern in ITEMS:
        if re.search(pattern, text):
            return {'slug': slug, 'label': label}
    if protein:
        return {'slug': slugify(protein), 'label': protein[0].upper() + protein[1:]}
    return {'slug': 'other', 'label': 'Other'}
