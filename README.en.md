<p align="center"><img src="static/mark.svg" width="72" alt=""></p>
<h1 align="center">Stashbook</h1>
<p align="center"><a href="README.md">Deutsch</a> · <strong>English</strong> · <a href="README.es.md">Español</a></p>

**How much is left, how long will it last and what did it cost?** Stashbook tracks your personal cannabis inventory on your own computer or Raspberry Pi. Open it in a desktop or mobile browser. Purchases, photos and records live in a local SQLite database. No cloud account is required.

[Install](#installation) · [Features](#features) · [User guide in German](docs/handbuch.md) · [Roadmap](TODO.md)

![Five sample strains with total stock, days left, average daily use, use today and stock value](docs/screenshots/en-stock.png)

## Features

| Area | What you can do |
| --- | --- |
| Inventory | Track purchases, batches, storage locations and prices. Reconcile stock by weight, set alerts and undo quick deductions. |
| Strain collection | Compare strains and batches using photos, notes, ratings, tags and whether you would buy them again. |
| Statistics | Estimate days left, see daily usage and days without recorded use, compare months and track a budget. |
| Profiles | Keep separate inventories with optional PINs. Protect the whole app with a shared PIN or password if you choose. |
| Data | Schedule backups with photos, restore a snapshot, export CSV or JSON and review purchases before importing. |
| [REST API](docs/api.md) from v1.1 | Read stock levels, days of supply and alerts using a separate key per application. Optionally share strain names and amounts. |
| [Home Assistant](docs/home-assistant.md#english) from v1.2 | View days of supply and total stock. Enable four additional entities if needed. |
| Devices | Choose German, English or Spanish, use light or dark mode and optionally install the web app. |

| Statistics and budget | Mobile |
| --- | --- |
| [![Dark mode with monthly budget and usage chart](docs/screenshots/en-stats.png)](docs/screenshots/en-stats.png) | [![Mobile inventory with today's use and a quick deduction](docs/screenshots/en-mobile.png)](docs/screenshots/en-mobile.png) |

All screenshots use fictional data.

## Installation

**[Download Stashbook v1.2.1](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.1)** · Source code and Docker images for Linux on AMD64 and ARM64.

[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration)

### Docker Compose

Install Docker with Compose v2 on a Linux PC or a Raspberry Pi with a 64-bit OS. Save the [ready-to-use compose.yaml](https://github.com/LoopyCGN/stashbook/releases/download/v1.2.1/compose.yaml) in an empty directory and open a terminal there. Docker downloads the matching AMD64 or ARM64 image.

```sh
docker compose up -d
docker compose ps
```

Open [http://localhost:8080](http://localhost:8080) on the same machine. The first inventory is empty. Select **EN** in the language menu. Go to **Settings → Data and security** to enable the optional app lock. Record a purchase to add your first strain.

**Connect to the Pi from a phone or PC.** Create a file named `.env` next to `compose.yaml`. Replace the sample address with the Pi’s LAN address and choose a free port.

```dotenv
STASHBOOK_BIND_IP=192.168.1.50
STASHBOOK_PORT=8080
```

Run `docker compose up -d` again. In this example you would open `http://192.168.1.50:8080`. With no lock enabled, anyone who can reach the app can view and change data. Keep access within a trusted network. Avoid public port forwarding. HTTP carries PINs and content in plain text.

**Storage and updates.** The `stashbook_stashbook-data` volume mounts at `/app/instance`. Keep your project name and `.env`. Before updating, download a backup to another device. Set the desired version in `.env`, for example `IMAGE_TAG=v1.2.1`, then update the container.

```sh
docker compose pull
docker compose up -d
```

With `IMAGE_TAG=stable`, each pull fetches the latest stable version. Stop with `docker compose stop` and check logs with `docker compose logs --tail=80`. **`down -v` deletes the volume and its local backups.**

**Build from source.** Extract the source archive, open the project directory containing the [build configuration](compose.yaml) and run `docker compose -p stashbook up -d --build`. Keep your current project name for existing stacks.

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
