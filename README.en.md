<p align="center"><img src="static/mark.svg" width="72" alt=""></p>
<h1 align="center">Stashbook</h1>
<p align="center"><a href="README.md">Deutsch</a> · <strong>English</strong> · <a href="README.es.md">Español</a></p>

**How much is left, how long will it last and what did it cost?** Stashbook tracks your personal cannabis inventory on your own computer or Raspberry Pi. Open it in a desktop or mobile browser. Purchases, photos and records live in a local SQLite database. No cloud account is required.

[Install](#installation) · [Features](#features) · [User guide in German](docs/handbuch.md) · [Roadmap](TODO.md)

![Inventory with five sample strains, estimated days left and stock value](docs/screenshots/en-stock.png)

## Features

| Area | What you can do |
| --- | --- |
| Inventory | Track purchases, batches, storage locations and prices. Reconcile stock by weight, set alerts and undo quick deductions. |
| Strain collection | Compare strains and batches using photos, notes, ratings, tags and whether you would buy them again. |
| Statistics | Estimate days left, see daily usage and days without recorded use, compare months and track a budget. |
| Profiles | Keep separate inventories with optional PINs. Protect the whole app with a shared PIN or password if you choose. |
| Data | Schedule backups with photos, restore a snapshot, export CSV or JSON and review purchases before importing. |
| [REST API](docs/api.md) from v1.1 | Read stock levels, days of supply and alerts using a separate key per application. Optionally share strain names and amounts. |
| [Home Assistant](docs/home-assistant.md#english) from v1.2 | Track stock and days of supply. Trigger automations when stock runs low or runs out. |
| Devices | Choose German, English or Spanish, use light or dark mode and optionally install the web app. |

| Statistics and budget | Mobile |
| --- | --- |
| [![Dark mode with monthly budget and usage chart](docs/screenshots/en-stats.png)](docs/screenshots/en-stats.png) | [![Mobile inventory](docs/screenshots/en-mobile.png)](docs/screenshots/en-mobile.png) |

All screenshots use fictional data.

## Installation

**[Download Stashbook v1.2.0](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.0)** · Source code and Docker images for Linux on AMD64 and ARM64.

### Docker Compose

Install Docker with Compose v2 on a PC or a Raspberry Pi running a 64-bit OS. Choose **Code → Download ZIP**, extract the archive and open a terminal in the folder containing [compose.yaml](compose.yaml). This builds the image from source.

```sh
docker compose -p stashbook up -d --build
docker compose -p stashbook ps
```

Open [http://localhost:8080](http://localhost:8080) on the same machine. The first inventory is empty. Select **EN** in the language menu. Go to **Settings → Data and security** to enable the optional app lock. Record a purchase to add your first strain.

**Connect to the Pi from a phone or PC.** Create a file named `.env` next to `compose.yaml`. Replace the sample address with the Pi’s LAN address and choose a free port.

```dotenv
STASHBOOK_BIND_IP=192.168.1.50
STASHBOOK_PORT=8080
```

Run `docker compose -p stashbook up -d` again. In this example you would open `http://192.168.1.50:8080`. With no lock enabled, anyone who can reach the app can view and change data. Keep access within a trusted network. Avoid public port forwarding. HTTP carries PINs and content in plain text.

**Updates and storage.** The Docker volume `stashbook_stashbook-data` mounts at `/app/instance`. Keep the same project name. Back up your data, extract the new source, copy your `.env` and repeat the command with `--build`. Stop with `docker compose -p stashbook stop`. Check logs with `docker compose -p stashbook logs --tail=80`. Running `down -v` deletes the volume and its backups.

[Portainer](docs/portainer.md#english)

### Without Docker

From the extracted folder on Linux or WSL with Python 3.13 and `venv`, run the following commands. The database is `instance/stashbook.sqlite3`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/waitress-serve --listen=127.0.0.1:8080 --call app:create_app
```

### Web app and privacy

Browser access works over HTTP or HTTPS. For installation on iPhone or PC, open the site over trusted HTTPS using a reverse proxy or an optional service such as Tailscale Serve. In Safari use **Share → Add to Home Screen**. In Chrome or Edge use **Install app**. The server must remain reachable.

Local search and reports run on your server. An explicit online lookup sends the query to CannaLib. Checking for updates manually fetches public version numbers from GitHub.

### Backups and imports

Open **Settings → Data and security**. Save the unencrypted backup on another device. Only automatic copies expire. Restoring a server snapshot replaces every profile, including photos and profile PINs. Stashbook takes a safety copy first and keeps the current app lock and schedule. To reset a forgotten app password, run `docker compose -p stashbook exec stashbook flask --app app:create_app reset-app-password`.

For purchase imports use the exported CSV header or a JSON array with the same keys. Required fields are `strain`, `purchased_on` (YYYY-MM-DD), `amount_mg` and `price_cents` (total price). Use UTF-8, up to 1,000 purchases and 1 MiB. Review skipped rows and confirm the valid purchases. Deductions, stock counts and photos require a full backup to transfer.

## License

Stashbook is released under the [GNU GPL v3.0](LICENSE) (GPL-3.0-only). [Catalogues and fonts](docs/credits.md) have separate licenses.
