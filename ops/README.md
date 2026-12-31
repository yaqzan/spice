# Hosting Spice

Three ways to run it, from the most private to the most public:

| how | who can reach it |
|---|---|
| `127.0.0.1` and Tailscale (the default) | your own devices |
| a tailnet-only domain name | your own devices, to look; changes still need the Tailscale address |
| a Cloudflare tunnel | everyone, to look; only your own devices can change anything |

[INSTALL.md](../INSTALL.md) covers the first. A tailnet is the private network Tailscale makes between your devices.

## What a stranger can and cannot reach

| open to anyone (GET only) | needs a tailnet address |
|---|---|
| `/api/health`, cut down for strangers | `/api/ask`, the one that spends money |
| `/api/rack`, stock and usage included | `/api/settings`, to read or write |
| `/api/demo`, one frozen example recipe | `/api/models` |
| `/api/recipes` and `/api/recipes/<id or slug>`: the cookbook with scores, rating notes left out | every change: stock, layout, ratings, photos, archive |
| `/api/recipes/<id or slug>/photo` | |
| the web app's own files | |

- **Everything is private unless it is listed** in `PUBLIC_ENDPOINTS` in `spice/api.py`. A new route that nobody listed
  answers 401.
- **A recipe shows more than the card does.** Visitors can read the exact words you typed for it, the model and what it
  cost. An archived recipe leaves the list, but anyone with its link or number can still open it.
- **A stranger's `/api/health`** has only `status`, `authed: false`, `jars`, `theme` and `version`.

## The network is the only credential

A request from `100.64.0.0/10`, the range Tailscale uses, is the owner. Everything else is a visitor.

- The check uses the address of the TCP connection and never a header, because anyone can send an `X-Forwarded-For`.
- `cloudflared` runs on the same computer, so visitors through the tunnel arrive from `127.0.0.1`. Whatever `127.0.0.1`
  can do, the internet can do.
- The name in the request has to be Spice's own: the Tailscale address, the computer's Tailscale name, or `127.0.0.1`.
  Any other name gets the visitor's view, even from your own device. Otherwise a website could point its own name at
  this computer and read your settings through your browser.
- A change also has to come from Spice's own page. Browsers name the website that sent it (`Origin`), and any other site
  gets a 403, so a page you have open elsewhere can't change your rack or spend your credit. Scripts send no `Origin`
  and work as before.
- Don't count on nobody knowing the hostname. Certificate logs publish every new name within minutes, and bots try
  them.
- The cost is that nobody gets to the private side without Tailscale, including you.

### The one exception: `SPICE_OPEN`

```powershell
$env:SPICE_OPEN = '1'; .\.venv\Scripts\python.exe -m spice serve   # setup and development only
```

Every caller is then the owner. **Never set it on a server with a tunnel or a proxy in front of it:** it hands the
internet your OpenRouter credit and your data. It is an environment variable so that no click can leave it on. The
server prints a warning at start, and Settings shows a red one while it is on.

### The daily limit

`daily_ask_limit` (60, on the Settings page) caps the paid model calls in a day and is checked before each request. It
also stops a client stuck in a loop. `0` removes it.

## The tunnel

You need a domain on Cloudflare and `cloudflared`.

1. `cloudflared tunnel login`, then `cloudflared tunnel create spice`. It prints the tunnel's id.
2. Copy `ops/cloudflared-config.example.yml` to `ops/cloudflared-config.yml` (gitignored). Fill in the id, the path to
   its credentials file, and your hostname.
3. Put your address in `.env`: `SPICE_PUBLIC_ORIGIN=https://spice.example.com`. Restart the server from a new window,
   so that `SPICE_OPEN` is not set.
4. Check the lock **before** it is reachable. This must print 401:

   ```powershell
   curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:5003/api/settings
   ```
5. Point the name at the tunnel, and run it:

   ```powershell
   cloudflared --config ops/cloudflared-config.yml tunnel route dns <tunnel-id> spice.example.com
   cloudflared tunnel --config ops/cloudflared-config.yml run spice
   ```

Always pass `--config` and the id to `route dns`. If `~/.cloudflared/config.yml` names another tunnel, the command uses
that one and ignores the name you typed. `--overwrite-dns` repairs a wrong record. Errors 502 for about 30 seconds
after the tunnel restarts are normal.

**Check:** `https://spice.example.com/api/health` says `"authed":false`, and `/api/settings` there answers 401.

## Tailscale and reboots

After a reboot the app can start before Tailscale has an address. The public side then works while your own devices get
"connection refused". Two things handle it, and both are needed:

- **In the app** (`_serve_tailnet` in `spice/api.py`): a thread tries the Tailscale address every 15 seconds until it
  can listen there. It has to catch `SystemExit`, because werkzeug exits when it can't bind. `config.tailscale_ip()`
  must never be cached.
- **In the watchdog** (`Test-Tailnet`): if Tailscale has an address and nothing has listened on it for 60 seconds, it
  restarts the app. That covers the rest, such as the address changing.

## The Windows watchdog

`ops\windows\install-tasks.ps1` registers a task that runs `watchdog.ps1` every five minutes and at logon. It starts
the app if it is down, and the tunnel if `ops\cloudflared-config.yml` exists.

| option | default | what it is |
|---|---|---|
| `-Python` | `python` | the Python to run it with. Give the full path of the one in `.venv` |
| `-Port` | `5003` | the port to check and to start on |
| `-Tunnel` | `spice` | the tunnel's name |
| `-Controller` | none | your own service script, called as `<script> start -Service spice-api` or `spice-tunnel` |

Its log is `ops\windows\logs\watchdog.log`.

## A name of its own, for your devices only

Instead of the tunnel, a public DNS record can point at this computer's private Tailscale address. The name then
resolves for everyone and connects only from your tailnet. A name can use the tunnel or this, and switching means
changing the DNS record.

1. Get a Caddy that includes the Cloudflare DNS module, from
   https://caddyserver.com/download?package=github.com%2Fcaddy-dns%2Fcloudflare. The one from winget doesn't have it,
   and the certificate depends on it, since Let's Encrypt can't reach a private address.
2. In Cloudflare, make an API token with *Edit zone DNS* for your one domain, and set it as `CLOUDFLARE_API_TOKEN`.
3. Copy `ops/Caddyfile.example` to `ops/Caddyfile` (gitignored). Fill in your hostname and the address that
   `tailscale ip -4` prints. Check it with `caddy validate --config ops/Caddyfile`.
4. Add an `A` record for the name with that address, with Cloudflare's proxy turned off (grey cloud).
5. Run `caddy run --config ops/Caddyfile` from the repo folder.

Caddy connects from `127.0.0.1`, so Spice treats everyone who uses this name as a visitor, including you. To make
changes, use the `Tailnet peers` address the server prints.

If the name resolves and the connection hangs, the device is off the tailnet. If Caddy can't bind at startup, Tailscale
isn't up yet. When the Tailscale address changes, change it in the Caddyfile and in the DNS record.

## Not done, on purpose

- **No Cloudflare Access.** It would be a second set of accounts for one owner, and visitors are meant to see the site.
- **No Tailscale Funnel.** It is as public as the tunnel and gives nothing more.
