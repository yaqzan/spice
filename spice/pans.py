"""Which of the kitchen's two pans a recipe wants.

Worked out at read time from the recipe's free-text `pan`, never stored, so the
recipes saved before the card drew pans get one too.
"""

from __future__ import annotations

import re

CAST_IRON = 'cast_iron'
WOK = 'wok'

# Said once, on the step where the heat should already have come down.
CAST_IRON_NOTE = 'Cast iron stays hot: turn down early.'

_LID = re.compile(r'\blidded\s+|\s+(?:with|and)\s+(?:a\s+)?(?:[\w-]+\s+){0,2}lid\b',
                  re.IGNORECASE)


def name(text) -> str:
    """The pot, without the reasons after the dash and without the lid."""
    head = re.split(r'\s+[-—–]\s+|[,;]', str(text or ''), maxsplit=1)[0]
    head = _LID.sub('', head).strip()
    return head[:1].upper() + head[1:]


def kind(text) -> str | None:
    """CAST_IRON, WOK, or None for a pot that is neither (a Dutch oven)."""
    head = name(text).lower()
    # Carbon steel means the wok: it is the only carbon steel in this kitchen.
    if re.search(r'\bwok\b|carbon.?steel', head):
        return WOK
    if re.search(r'cast.?iron', head) and 'dutch' not in head:
        return CAST_IRON
    return None


def mark(payload: dict) -> None:
    """Add `pan_kind`, `pan_name` and, for cast iron, one step's `pan_note`."""
    payload['pan_kind'] = kind(payload.get('pan'))
    payload['pan_name'] = name(payload.get('pan'))
    steps = [s for s in payload.get('steps') or [] if isinstance(s, dict)]
    for step in steps:
        step.pop('pan_note', None)
    if payload['pan_kind'] != CAST_IRON:
        return
    for step in steps:
        title = str(step.get('title') or '')
        text = f"{title} {step.get('body') or ''}"
        # Rice goes in its own saucepan.
        if (step.get('heat') in ('low', 'medium_low') and 'rice' not in title.lower()
                and re.search(r'simmer|braise', text, re.IGNORECASE)):
            said = f"{step.get('body') or ''} {step.get('watch_for') or ''}"
            if not re.search(r'cast.?iron', said, re.IGNORECASE):
                step['pan_note'] = CAST_IRON_NOTE
            return
