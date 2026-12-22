"""A recipe's picture: the cook's own photo of the finished dish.

Photos live in `data/photos/` (gitignored) and are public once added. Every
upload is redrawn onto a blank image before it is saved, so nothing the phone
wrote into the file (location, device, time) reaches the page. Replacing or
removing one moves the old file to `data/photos/old/`.
"""

from __future__ import annotations

import io
import time

from PIL import Image, ImageOps

from . import config

TYPES = ('image/jpeg', 'image/png', 'image/webp')
MAX_BYTES = 25 * 1024 * 1024
FULL = 1600     # longest side of the picture on the recipe
THUMB = 240     # square in the cookbook list


def folder():
    return config.DATA_DIR / 'photos'


def filename(recipe_id: int, thumb: bool = False) -> str:
    return f"{int(recipe_id)}{'.thumb' if thumb else ''}.jpg"


def url(recipe_id: int) -> str | None:
    """Where the picture is served, or None. The stamp changes when it does."""
    try:
        stamp = (folder() / filename(recipe_id)).stat().st_mtime_ns
    except FileNotFoundError:
        return None
    return f'/api/recipes/{int(recipe_id)}/photo?v={stamp}'


def save(recipe_id: int, data: bytes) -> None:
    try:
        with Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as source:
            upright = ImageOps.exif_transpose(source).convert('RGB')
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError('That is not a JPEG, PNG or WebP photo.') from exc

    clean = Image.new('RGB', upright.size)
    clean.paste(upright)
    clean.thumbnail((FULL, FULL))

    folder().mkdir(parents=True, exist_ok=True)
    staged = []
    for thumb, image in ((False, clean), (True, ImageOps.fit(clean, (THUMB, THUMB)))):
        target = folder() / filename(recipe_id, thumb)
        temp = target.with_suffix('.tmp')
        image.save(temp, 'JPEG', quality=85)
        staged.append((temp, target))
    # Both written before the old pair is touched: a full disk keeps the old one.
    remove(recipe_id)
    for temp, target in staged:
        temp.replace(target)


def remove(recipe_id: int) -> None:
    stamp = time.time_ns()
    for thumb in (False, True):
        current = folder() / filename(recipe_id, thumb)
        if current.is_file():
            (folder() / 'old').mkdir(exist_ok=True)
            current.replace(folder() / 'old' / f'{stamp}-{current.name}')
