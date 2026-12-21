"""The readable part of a shareable URL."""

from __future__ import annotations

import re
import unicodedata

MAX_LENGTH = 60


def slugify(text: str) -> str:
    """"Za'atar Chicken (first cook)" -> "zaatar-chicken-first-cook".

    Never all digits: `/recipe/12` means recipe id 12, so a slug must not be
    able to shadow one.
    """
    plain = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode()
    plain = re.sub(r"['`]", '', plain.lower())
    slug = re.sub(r'[^a-z0-9]+', '-', plain).strip('-')
    if len(slug) > MAX_LENGTH:
        slug = slug[:MAX_LENGTH + 1].rsplit('-', 1)[0][:MAX_LENGTH]
    if not slug:
        return 'recipe'
    return f'recipe-{slug}' if slug.isdigit() else slug
