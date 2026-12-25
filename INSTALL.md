# Installing Spice

Written so that a coding agent can follow it from top to bottom, and a person can too. Each step ends with a check.
Don't go on until it passes.

**If you are an agent, first:**

- Work in the folder you cloned. Recipes, keys and photos belong in `data/` and `.env`, which are gitignored. The
  user's jars go in `spice/rack.py`, which is tracked, so never push it anywhere without asking.
- `AGENTS.md` is for changing the code. Some of its commands only work on the author's own computer.
- **Ask user** marks a step that needs their answer, their login or their money. Do the rest without asking.
- Never bind the server to `0.0.0.0`. Never put `SPICE_OPEN=1` in `.env`, a scheduled task or a startup script.
- Asking for a recipe costs money, both in the app and with `spice ask`. Don't do it to test something.
- Commands are for PowerShell, run from the repo folder. On macOS or Linux, write `.venv/bin/python` for
  `.\.venv\Scripts\python.exe`, `curl` for `curl.exe`, and `SPICE_OPEN=1` in front of the command where `$env:` is
  used. I have only run it on Windows.

Steps 1 to 6 give you a working app with your own rack. The rest are optional.

## 1. Check what's there

| need | check | if it's missing |
|---|---|---|
| Python 3.11 or newer | `python --version` | https://www.python.org/downloads/ |
| Node 18 or newer | `node --version` | https://nodejs.org |
| Git | `git --version` | https://git-scm.com/downloads |
| Port 5003 free | `Get-NetTCPConnection -LocalPort 5003 -State Listen` finds nothing | After cloning, copy `.env.example` to `.env` and set `SPICE_PORT` |

## 2. Install and start

```powershell
git clone https://github.com/yaqzan/spice
cd spice
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m spice serve
```

The last command keeps running: that is the server. Leave it open, or start it in the background. "Tailscale not up
yet" in its output is fine.

**Check:** the tests end in `passed` with none failed, and in a second window:

```powershell
curl.exe -s http://127.0.0.1:5003/api/health
```

answers `"authed":false`, `"jars":66` and `"status":"ok"`. http://127.0.0.1:5003 shows an example recipe and a drawing
of my rack.

## 3. See the owner's side

At `127.0.0.1` you are a visitor, and the private pages stay closed. To open them while you set things up, stop the
server and start it like this:

```powershell
$env:SPICE_OPEN = '1'
.\.venv\Scripts\python.exe -m spice serve
```

This treats every caller as the owner. That is fine while only this computer can reach the port. Before you add a
tunnel or a proxy, close that window and start the server from a new one.

**Check:** the output has a line starting `!! SPICE_OPEN=1`, and `/api/health` now says `"authed":true`.

## 4. Put the user's jars on the rack

The rack that comes with the repo is mine. Do this before asking for any recipes, because it starts the database again.

**Ask user** for these, and accept photos or a rough list:

1. Every jar on the spice shelf, left to right and top to bottom, and which shelf or rack each is on.
2. What sits by the stove (salt, pepper, MSG), and the sauces and pastes in the fridge.
3. Which salt they use, by brand.
4. Anything empty, nearly empty or unlabelled.
5. What is always in the kitchen but isn't a jar, such as fresh garlic or rice.

Read the list back to them before you edit anything. Then, in `spice/rack.py`:

- **`SPICES`** holds the spice jars, **`STOVE`** the jars by the stove, and **`FRIDGE`** the sauces and pastes. Delete
  the entries they don't own. Keep the entry whose key is `salt`: the card points at it.
- **Read the note on every entry you keep.** The model follows it. Many are true anywhere ("burns fast, add it after
  the sear"). Some are about my kitchen: "BEING USED UP", a brand, a bad dinner, a spice I dislike. Rewrite those.
- **Add an entry for each jar that isn't there**, copying the closest one. The fields, in order:

  | field | what to put |
  |---|---|
  | key | a short id in lower case with underscores, unique, never changed later |
  | name | what the label says |
  | aliases | other names a recipe might use. Write a single one as `('jeera',)`, with the comma |
  | form | one of `FORMS` near the top of the file |
  | stage | when it goes in the pan, one of `STAGES` |
  | burns | `True` if it scorches in a hot dry pan |
  | heat | 0 to 10, and 0 for anything that isn't hot |
  | colour | the colour of what is in the jar, such as `'#9c7a4a'` |
  | note | one or two sentences on how to use it and how it goes wrong |
  | salt | grams of salt in a tablespoon, for sauces and salted blends. Milligrams of sodium per tablespoon × 0.00254 |

- **`DEFAULT_LAYOUT`** is where each jar sits. Every jar appears once. Each inner tuple is a row, listed from the left.
  A row with one jar needs a comma after it, `('curry_leaves',)`, and an empty shelf is `()`. The `left` and `right`
  racks take up to seven jars in a row, and only jars from `SPICES`. A jar from `SPICES` can go on any shelf.
- **`HEAT_DIAL`** lists the jars that the Mild / Medium / Hot control changes. Remove the ones that are gone, and add
  any plain chile that is new.
- **`STAPLES`** is what is always in the kitchen. **`RACK_LABELS`** has the shelf names, if "Left Rack" is wrong.

The new layout is only read into a new database, so the old one has to go. First make sure that it is empty:

```powershell
.\.venv\Scripts\python.exe -m spice stats
```

It must say `recipes: 0`. If it doesn't, this is an install that is already in use: stop and **ask user**. Otherwise stop
the server, delete the database and print the rack:

```powershell
Remove-Item data\spice.db*
.\.venv\Scripts\python.exe -m spice rack
.\.venv\Scripts\python.exe -m spice reshelve
```

**Check:** `rack` prints every jar once, in the place the user described, and `reshelve` ends in `dry run`. A mistake
in the layout stops both with a `ValueError` that names the jar: `jar missing from the default layout`,
`jar placed twice`, `unknown jar in the default layout` or `unknown jar on the heat dial`. A `KeyError` from `reshelve`
means a jar from `STOVE` or `FRIDGE` is on the left or right rack.

Next, check that ordinary names find the right jar. Replace these with names for the jars you added:

```powershell
.\.venv\Scripts\python.exe -c "from spice import rack; [print(n, '->', getattr(rack.resolve(n), 'name', None)) for n in ('ground cumin', 'black pepper', 'soy sauce')]"
```

**Check:** each prints the jar the user would reach for. `None` means a recipe will put it on the shopping list. If the
wrong jar comes up, two entries share a name or an alias: take it out of one of them.

Mark what is empty with `.\.venv\Scripts\python.exe -m spice stock cumin out`, using the jar's name. Then save the
rack, so that later updates merge into it:

```powershell
git add spice/rack.py
git commit -m "My rack"
```

From here `pytest` fails on names for jars you removed (`test_resolve_aliases`), because those tests describe my rack.
`test_every_jar_we_own_is_placed_exactly_once` must still pass. The example recipe that visitors see uses my jars too,
so some of them move to its shopping list.

## 5. Set the salt and the taste

**Ask user** which of these they are closest to, and start the server as in step 3:

| setting | choices |
|---|---|
| `salt_brand` | `diamond_crystal` (2.8 g a teaspoon), `morton_kosher` (4.8 g) or `table` (6.0 g). For another salt, weigh a level teaspoon and pick the nearest |
| `heat_tolerance` | `1` to `5` |
| `acid_policy` | `none`, `background` or `free`: how sour a dish may be |
| `salt_grams_per_lb` | `7.5` is my baseline, 1.65% of the meat's weight. That is bold, and most recipes use 1 to 1.5% (`4.5` to `6.8`) |

They are on the Settings page, or send them all at once:

```powershell
$body = @{ salt_brand = 'morton_kosher'; heat_tolerance = '3'; acid_policy = 'free'; salt_grams_per_lb = '6' } | ConvertTo-Json
(Invoke-RestMethod http://127.0.0.1:5003/api/settings -Method Post -ContentType application/json -Body $body).settings
```

The rest of the taste profile is text in `spice/prompt.py`. Rewrite the paragraph starting `Taste profile:` in
`COOK_PROFILE` with what the user likes and dislikes. Mine asks for salty, garlicky, spicy food and no lemon. Read
`PROTEIN_RULES` as well: it describes my pans and the way I cook steak and chicken. Commit the change like the rack.

**Check:** this prints what the model will be told. It costs nothing.

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m spice prompt | Select-String "Taste profile|kitchen's salt|Baseline target"
```

It shows their profile, their salt and their baseline. Without the first line, `prompt` stops with a
`UnicodeEncodeError` on Windows.

## 6. Add a key and ask for a recipe

**Ask user** to make a key at https://openrouter.ai/keys, add some credit and set a spending limit on the key. They
should save it themselves as the only line in `data\openrouter.key`, in Notepad or another editor, so that it never
passes through the chat. The server reads it straight away.

**Check:** with `SPICE_OPEN=1`, `/api/health` says `"openrouter":true`.

**Ask user** before the first recipe, since it costs money. It is usually one model call, and up to three when the
answer comes back in the wrong shape. They type what they are cooking on the front page, and it takes up to three
minutes.

**Check:** the recipe opens with jars lit up on their rack.

## 7. Optional: use it from a phone, with Tailscale

This is also how you use Spice every day without `SPICE_OPEN`. [Tailscale](https://tailscale.com) connects your own
devices privately. **Ask user** to install it on this computer and on the phone, and to sign in to the same account on
both.

Start the server in a new window, so that `SPICE_OPEN` is not set. It finds the Tailscale address by itself.

**Check:** the output has `Tailnet peers: http://<computer>.<tailnet>.ts.net:5003` and no `SPICE_OPEN` warning. That
address opens the page asking what you're cooking, on the phone and on this computer. If only the phone fails, Windows
Firewall may be blocking Python: **ask user** to allow it for private networks.

On an iPhone, open the address in Safari, then Share, then Add to Home Screen.

Every device on the tailnet counts as the owner, so don't do this on one you share with people you wouldn't give your
key to.

## 8. Optional: put it on the internet

Visitors can see the rack, the cookbook with its scores, and the photos. For each recipe they can also read the exact
words the user typed, the model and what it cost. An archived recipe leaves the list, but anyone with its link or number
can still open it. They can't ask for recipes or change anything.
**Ask user** first. It needs a domain on Cloudflare and `cloudflared`. The steps are in [ops/README.md](ops/README.md).

## 9. Optional: keep it running on Windows

A scheduled task checks every five minutes that the app is up, and the tunnel if there is one, and starts what is down:

```powershell
powershell -ExecutionPolicy Bypass -File ops\windows\install-tasks.ps1 -Python "$PWD\.venv\Scripts\python.exe"
```

**Check:** stop the server and wait six minutes. `/api/health` answers again, and `ops\windows\logs\watchdog.log` says
why.

## Changing the rack later

Once there are recipes, keep the database. A new jar goes in `spice/rack.py` in an empty place at the end of a row, and
it shows up after a restart. If you stop buying a jar, mark it `out` and leave its entry in the file: re-shelving fails
on a jar that has a place in the database and no entry.

## Updating

```powershell
git pull --no-rebase --no-edit
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

If `spice/rack.py` or `spice/prompt.py` conflicts, keep the user's jars and taste, and take the rest from the update.
Restart the server.

**Check:** `.\.venv\Scripts\python.exe -m spice rack` still prints their jars.

## Removing it

Remove the scheduled task if you made one: `schtasks /delete /tn "Spice Watchdog" /f`. Delete the tunnel and its DNS
record in Cloudflare if you made those, and the key at OpenRouter. Then delete the folder. **Ask user** first: `data/`
holds their recipes, ratings and photos, and there is no other copy.
