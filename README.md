# Spice

![The rack view, jars lit up for a recipe](docs/screenshot.webp)

Tell Spice what you're cooking and it writes a recipe from the spices you own, then draws your rack with the right jars
lit up and numbered in the order they go in the pan.

- **Find the jar.** Every recipe is checked against a list of the jars you have and where each one sits. Anything you
  don't own goes on the shopping list.
- **Measure once.** Spices are grouped into numbered bowls, one for each moment something goes in the pan.
- **Get the salt right.** A teaspoon of table salt weighs more than twice as much as one of Diamond Crystal, so recipes
  keep salt in grams and the card shows spoons of the brand on your counter.
- **Teach it your taste.** Rate a dish after you cook it, including whether the salt or heat was off, and the next
  recipe takes that into account.
- **Adjust at the stove.** Change the number of people or turn the heat up or down, and the amounts follow.

It needs Python and Node. Recipes are written by a model through [OpenRouter](https://openrouter.ai), which needs an
account and charges for each one. [Tailscale](https://tailscale.com), which is free for personal use, is how you reach
it from a phone. You can look around without either.

Mine runs at https://spice.yaqzan.dev, where you can see my rack and cookbook.

## Install

**Have an agent do it.** Give this to Claude Code, or any coding agent that can run commands on your computer:

```text
Install Spice from https://github.com/yaqzan/spice on this computer. Clone it, then follow
INSTALL.md from the top. Run the check at the end of each step, and stop to ask me where it says to.
```

It will ask what is on your shelf, because the rack in this repo is mine. A list or a photo is enough.

**Or do it yourself.** With Python 3.11 or newer and Node 18 or newer, in PowerShell:

```powershell
git clone https://github.com/yaqzan/spice
cd spice
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m spice serve    # http://127.0.0.1:5003
```

That address shows what a visitor sees: the rack, the cookbook and one example recipe. [INSTALL.md](INSTALL.md) covers
the rest: your own jars, your key, your phone, and hosting.

## Using it

1. In **Settings**, pick the salt you use. A wrong answer here can double the salt in every dish.
2. On **Rack**, tap a jar to mark it low or out.
3. On the front page, say what you're cooking and how much of it.
4. Cook it, then rate it from its page. The ratings are the only thing Spice learns from.

After a few weeks, **Re-shelve** on the Rack page suggests moving the jars you use most to the top rows. It changes the
drawing, and moving the real jars is up to you.

The same things work from a terminal, with `.\.venv\Scripts\python.exe -m spice` in front:

| command | what it does |
|---|---|
| `serve` | run the app |
| `ask "pork belly" --lb 1.5` | write a recipe (costs money) |
| `rate 12 8 --salt -1` | rate recipe 12 an 8, a little under-salted |
| `log "Dish name" --cuisine Thai --rating 7` | record something you cooked without the app |
| `rack`, `stats` | print the shelves, or what you have cooked and used |
| `stock cumin out` | mark a jar `ok`, `low`, `using_up` or `out` |
| `reshelve` | list the moves it suggests; `--apply` saves them |
| `prompt` | print exactly what the model is sent |

## Who can do what

There is no login. Spice looks at the address a request comes from. Your own devices on Tailscale can do everything.
Everyone else, including a browser on the same computer at `127.0.0.1`, can only look.

`SPICE_OPEN=1` turns that off and treats every caller as you. It is for trying Spice out or working on the code.
**Never set it on a server the internet can reach.** A public tunnel arrives from `127.0.0.1` too, so strangers could
spend your OpenRouter credit and change your data. [ops/README.md](ops/README.md) lists what visitors can see.

A daily limit of 60 model calls protects your credit. You can change it in Settings.

## Your data

None of this is in git, so pulling updates doesn't touch it:

| where | what's in it |
|---|---|
| `data/spice.db` | recipes, ratings, stock, settings and where each jar sits. Created on first run |
| `data/rack.toml` | your jars and your taste, copied from `spice/rack.example.toml` |
| `data/openrouter.key` | your OpenRouter key |
| `data/photos/` | your photos of the dishes. Visitors can see them once added |
| `.env` | optional settings, copied from `.env.example` |
| `ops/cloudflared-config.yml`, `ops/Caddyfile` | your hosting, copied from the `.example` files |

Until you have a `data/rack.toml`, Spice shows my rack. INSTALL.md explains how to write yours.

## Settings

Salt, heat, acid, the model, the daily limit and the colours are on the Settings page. The rest go in `.env`, all
optional:

| key | what it does |
|---|---|
| `SPICE_PORT` | the port, 5003 unless you change it |
| `SPICE_DATA_DIR` | keep `data/` somewhere else |
| `SPICE_PUBLIC_ORIGIN` | your public address, used for share links and link previews |
| `SPICE_TODO_FILE` | a Markdown checklist that gets a "rate this" line for each new recipe |
| `OPENROUTER_API_KEY` | your key, if you'd rather keep it here than in `data/openrouter.key` |

## Layout

```text
spice/rack.example.toml  my jars: names, aliases, handling notes, starting shelf, taste
spice/rack.py            reads the jars, and matches names in a recipe to them
spice/prompt.py          what the model is told, rebuilt from your data for every request
spice/schema.py          the recipe format, name matching, measurements
spice/recipes.py         asking for a recipe, the rack view, re-shelving
spice/db.py              shelves, stock, recipes, ratings, spending
spice/auth.py            the Tailscale check and the daily limit
frontend/                the web app (React, TypeScript, Vite)
ops/                     hosting examples and a Windows watchdog
tests/                   pytest, with no network or key needed
```

I build this with coding agents. [AGENTS.md](AGENTS.md) is where they start, and the docs in `.claude/` are the
project's memory.

## License

MIT
