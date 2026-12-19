<p align="center"><img src="static/mark.svg" width="72" alt=""></p>
<h1 align="center">Stashbook</h1>
<p align="center"><strong>Deutsch</strong> · <a href="README.en.md">English</a> · <a href="README.es.md">Español</a></p>

**Wie viel ist noch da, wie lange reicht es und was kostet es?** Stashbook verwaltet deinen persönlichen Cannabisbestand auf deinem eigenen Rechner oder Raspberry Pi. Du nutzt es im Browser auf dem PC und dem Smartphone. Käufe, Fotos und Auswertungen bleiben in einer lokalen SQLite-Datenbank. Du brauchst kein Cloud-Konto.

[Installation](#installation) · [Funktionen](#funktionen) · [Handbuch](docs/handbuch.md) · [Roadmap](TODO.md)

![Bestandsübersicht mit fünf Beispielsorten, Gesamtbestand, Reichweite, durchschnittlichem und heutigem Verbrauch sowie Bestandswert](docs/screenshots/de-stock.png)

## Funktionen

| Bereich | Was du damit machen kannst |
| --- | --- |
| Bestand | Käufe, Chargen, Lagerorte und Preise erfassen. Restmengen wiegen, Warnungen setzen und Schnellabzüge rückgängig machen. |
| Sortenbuch | Sorten und Chargen anhand von Fotos, Notizen, Bewertungen, Tags und Wiederkaufwunsch vergleichen. |
| Statistik | Reichweite abschätzen, Verbrauch und konsumfreie Tage nachsehen, Monate vergleichen und das Budget im Blick behalten. |
| Profile | Getrennte Bestände mit jeweils eigener optionaler PIN führen. Auf Wunsch die gesamte App per PIN oder Passwort sperren. |
| Daten | Manuell oder automatisch inklusive Fotos sichern, eine Sicherung zurückspielen, CSV und JSON exportieren und Käufe mit Vorschau importieren. |
| [REST-API](docs/api.md) ab v1.1 | Bestand, Reichweite und Warnungen mit einem Leseschlüssel pro Anwendung abfragen. Sortendetails separat freigeben. |
| [Home Assistant](docs/home-assistant.md) ab v1.2 | Reichweite und Gesamtbestand anzeigen. Vier weitere Entitäten bei Bedarf aktivieren. |
| Geräte | Deutsch, Englisch oder Spanisch wählen. Helles und dunkles Design sowie eine optional installierbare Web-App nutzen. |

| Statistik und Budget | Smartphone |
| --- | --- |
| [![Statistik im dunklen Design mit Monatsbudget und Verbrauchsdiagramm](docs/screenshots/de-stats.png)](docs/screenshots/de-stats.png) | [![Mobiler Bestand mit Tagesverbrauch und Schnellabzug](docs/screenshots/de-mobile.png)](docs/screenshots/de-mobile.png) |

Alle Screenshots zeigen erfundene Beispieldaten.

## Installation

**[Stashbook v1.2.1 herunterladen](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.1)** · Quellcode und Docker-Images für Linux auf AMD64 und ARM64.

[![In Home Assistant Marketplace öffnen](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration)

### Docker Compose

Du brauchst Docker mit Compose v2 auf einem Linux-PC oder einem Raspberry Pi mit 64-Bit-System. Lade die [fertige compose.yaml](https://github.com/LoopyCGN/stashbook/releases/download/v1.2.1/compose.yaml) in einen leeren Ordner und öffne dort ein Terminal. Docker lädt das passende Image für AMD64 oder ARM64.

```sh
docker compose up -d
docker compose ps
```

Öffne auf demselben Gerät [http://localhost:8080](http://localhost:8080). Beim ersten Start ist der Bestand leer. Unter **Einstellungen → Daten und Sicherheit** kannst du den App-Schutz aktivieren. Mit **Kauf erfassen** legst du die erste Sorte an.

**Vom iPhone oder PC auf den Pi zugreifen** · Lege neben `compose.yaml` eine Datei `.env` an. Ersetze die Beispieladresse durch die LAN-IP des Pi. Den Port kannst du frei wählen.

```dotenv
STASHBOOK_BIND_IP=192.168.1.50
STASHBOOK_PORT=8080
```

Führe `docker compose up -d` erneut aus und öffne in diesem Beispiel `http://192.168.1.50:8080`. Ohne Schutz kann jeder mit Netzwerkzugriff deine Daten lesen und ändern. Beschränke den Zugriff auf vertrauenswürdige Geräte und vermeide eine öffentliche Portfreigabe. HTTP überträgt Inhalte und PINs im Klartext.

**Speicher und Updates.** Das Volume `stashbook_stashbook-data` liegt im Container unter `/app/instance`. Behalte den Projektnamen und die `.env` bei. Lade vor einem Update eine Sicherung auf ein zweites Gerät herunter. Setze dann in der `.env` die gewünschte Version, etwa `IMAGE_TAG=v1.2.1`, und aktualisiere den Container.

```sh
docker compose pull
docker compose up -d
```

Mit `IMAGE_TAG=stable` holt jeder Pull den jeweils aktuellen stabilen Stand. `docker compose stop` hält den Dienst an. `docker compose logs --tail=80` zeigt das Protokoll. **`down -v` löscht das Volume samt lokalen Sicherungen.**

**Aus dem Quellcode bauen.** Öffne den entpackten Quellcode mit der [Build-Vorlage](compose.yaml) im Projektordner und führe `docker compose -p stashbook up -d --build` aus. Bei einem bestehenden Stack den bisherigen Projektnamen verwenden.

[Portainer](docs/portainer.md#deutsch) · [Linux und systemd](docs/handbuch.md#dauerbetrieb-mit-systemd-wsllinux)

### Ohne Docker

Im entpackten Projektordner unter Linux oder WSL mit Python 3.13 und `venv` ausführen. Die Daten liegen unter `instance/stashbook.sqlite3`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/waitress-serve --listen=127.0.0.1:8080 --call app:create_app
```

### Web-App und Datenschutz

Der Browserzugriff funktioniert über HTTP und HTTPS. Für die [Installation als Web-App](docs/handbuch.md#stashbook-als-app-nutzen-optional) auf iPhone oder PC verwendest du eine vertrauenswürdige HTTPS-Adresse. Ein eigener Reverse Proxy oder Tailscale Serve sind zwei Möglichkeiten. Der Server muss erreichbar bleiben.

Sortensuche und Auswertungen laufen lokal. Nur eine ausdrücklich gestartete Online-Suche übermittelt den Suchbegriff an CannaLib. Die manuelle Updateprüfung ruft öffentliche Versionsnummern von GitHub ab.

### Sichern und aktualisieren

Unter **Einstellungen → Daten und Sicherheit** erstellst du eine Sicherung und lädst sie herunter. Schütze die unverschlüsselte Kopie und bewahre sie auf einem zweiten Gerät auf. Die Wiederherstellung in der App ersetzt alle Profile aus einer serverseitigen Sicherung. [Sicherungsplan, Wiederherstellung und Importformat](docs/handbuch.md#daten-und-sicherheit)

## Lizenz

Stashbook steht unter der [GNU GPL v3.0](LICENSE) (GPL-3.0-only). Für [Katalogdaten und Schriften](docs/credits.md) gelten eigene Lizenzen.
