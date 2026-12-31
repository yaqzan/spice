# AGENTS.md

## What this is

**Spice** answers "what do I do with pork belly" with a picture of the real rack, the right jars
lit up and numbered in pan order. Phone-first.

- Live at **https://spice.yaqzan.dev**, public on purpose. Anyone can read the rack, the demo and the
  cookbook (`/api/recipes`, GET only); asking (the spend), settings and every write need a **tailnet
  peer** (URL printed by `serve`). No access code (removed).
- **Public repo (github.com/yaqzan/spice), plug and play.** Owner state is gitignored: `data/`
  (DB + key), `.env` (`SPICE_PUBLIC_ORIGIN`, `SPICE_TODO_FILE`), `ops/cloudflared-config.yml`,
  `ops/Caddyfile` (`.example` copies tracked). No machine path, domain, tailnet name/IP or tunnel
  UUID in tracked files. Pre-2026-09-23 history: private `yaqzan/spice-archive`.

## Commands

```powershell
python -m spice serve            # API + built SPA on :5003 (loopback + tailnet)
python -m spice ask "pork belly" --lb 1.5 [--model X]
python -m spice prompt           # print the exact system prompt
python -m spice rate 12 8 --salt -1
python -m spice log "Title" --cuisine X [--rating N]   # record a dish cooked outside the app
python -m spice rack | stats | reshelve [--apply] | stock <spice> <state>
pytest                           # no network or API key needed

npm --prefix frontend run build  # tsc --noEmit && vite build
py -3.11 tools/make_icons.py     # favicon + home-screen icons -> frontend/public/
C:\Development\server.ps1 -Action start -Service spice    # api + tunnel (this machine)
# restarts on this machine: the shared "Sites Watchdog" task, C:\Development\Spore\ops\sites_watchdog.ps1
```

**`SPICE_OPEN=1` treats every caller as the owner. Development only:** the public tunnel lands on
loopback, so it opens the spend to the internet.

## Invariants

- **The rack file is the only place a spice name, alias or handling rule exists**: `data/rack.toml`
  if there is one, else `spice/rack.example.toml` (the owner's kitchen; what the live site reads).
  No spice name in TypeScript (a second list drifts). The sauce shelf is in it; each bottle's
  `salt_per_tbsp` is subtracted by the prompt.
- **Salt is stored in grams; the screen shows only spoons.** `recipes.decorate()` converts to
  spoons of the configured brand, prose included (`schema.spoonify`). Baseline **7.5 g/lb
  (1.65%)**, measured from every dish rated 8.5+; don't moderate it toward 1%. Table salt 6.0 g/tsp
  vs Diamond Crystal 2.8 g/tsp: mixing them up by volume is a 2x error. The salt jar label reads
  the same setting.
- **The card speaks to the cook in second person.**
- **A recipe's slug is a link already sent: never change or reuse it** (`db._ensure_slugs` fills
  blanks only). `/recipe/<id>` keeps working (vault reminders).
- **Cookbook items (`/cookbook/<item>`) come from `items.py`, at read time**, never stored.
- **The pan drawn on a card comes from `pans.py`, at read time**: cast iron or wok (the kitchen's
  two), else the pot's name. No lid, no reasons on the card; a lid belongs in the step.
- **Photos are public once added.** `photos.py` redraws every upload so no location data survives,
  and moves replaced or removed ones to `data/photos/old/`. Upload is raw image bytes, never a form
  (a browser sends another site's form post without asking first; `own_origin` is then the only stop).
- **A tailnet peer address is the only credential, judged on the TCP socket, never a header**
  (`X-Forwarded-For` is forgeable via the public tunnel). Bind loopback + tailnet address, never
  `0.0.0.0`. Don't bring back a shared code. The `Host` header may only take access away: a name
  that isn't Spice's own is a visitor (`auth.own_host`).
- **A write with a foreign `Origin` gets 403** (`auth.own_origin`: the socket's address and this
  machine's names, never the `Host` header), and the API sends no CORS headers.
- **The spend cap counts billed API calls, not saved recipes.** One failure can bill three calls.
- **`rack.STAGES` is chronological; `schema.group_blend()` numbers the bowls from it.** A stage is
  a physical premix bowl, so reordering the tuple reorders the counter. Steps name a bowl instead
  of re-listing spices.
- **The people and heat dials are applied server-side from the stored numbers**, never compounded.
  Only `rack.HEAT_DIAL` jars and fresh chiles move with heat. See scaling.md.
- **Every jar is placed exactly once**, checked at boot. Layout writes are all-or-nothing.
- **A jar is the same size on every shelf.** Each SVG caps width by jar count.
- **Never write a relative date without the absolute one beside it.** The prompt states today's
  date first; every entry carries its real date.
- **`127.0.0.1`, never `localhost`** (IPv6-first resolution doubles timeouts).
- **Bulk mutations dry-run by default**, `--apply` to commit.
- **`server.ps1` python services use `py -3.11`**, not bare `python`.

## Layout

rack file -> `rack.py` registry -> `prompt.py` (built per request) -> OpenRouter -> `schema.normalise()` ->
SQLite -> `api.py` -> SVG rack + recipe card.

| Module | Owns |
|---|---|
| `rack.example.toml` | The jars, default shelf, heat dial, always-in list, taste profile |
| `rack.py` | Reads and checks that file; name resolution, stages |
| `items.py`, `slugs.py` | Protein -> cookbook item; shareable URL names |
| `pans.py`, `photos.py` | Which pan a card draws; dish pictures and their files |
| `schema.py` | JSON contract, name resolution, units |
| `prompt.py` | System prompt, built from live state |
| `db.py` | Layout, stock, recipes, ratings, spend ledger |
| `auth.py` | Tailnet check, daily spend cap |
| `recipes.py` | Request pipeline, rack view, re-shelve |
| `vault.py` | Rating reminder line |
| `themes.py` | Colour scheme names (colours are in `styles.css`) |

## Detail

- [rack.md](.claude/docs/rack.md): shelves, jar drawing, name resolution
- [prompt.md](.claude/docs/prompt.md): every prompt rule and its evidence
- [scaling.md](.claude/docs/scaling.md): people and heat dials, scant/heaped rounding, what scales
- [audit.md](.claude/docs/audit.md): review of the chat project this replaced
- [vault.md](.claude/docs/vault.md): the Obsidian rating reminder
- [theme.md](.claude/docs/theme.md): colour schemes, the theme setting, the preview tool
- [ops/README.md](ops/README.md): hosting, what's public, tunnel, tailnet-only variant
