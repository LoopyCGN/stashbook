# Stashbook – Roadmap und Aufgaben

Stand **v1.2.1**. Die [README](README.md) beschreibt Funktionen und Installation.

## v0.8.0 – Bestand im Alltag

### Inventur statt manueller Schwundbuchung

- [x] **Inventur pro Kauf.** Die App zeigt die Differenz zum gewogenen Rest und speichert sie nach Bestätigung als Bestandskorrektur. „Schwund“ entfällt als Auswahl für neue Abzüge.

In allen drei Beispielen zeigt Stashbook vor dem Wiegen 2,65 g an.

| Gewogen | Korrektur | Neuer Bestand |
| --- | --- | --- |
| 2,42 g | −0,23 g | 2,42 g |
| 2,65 g | keine Buchung | 2,65 g |
| 2,80 g | +0,15 g | 2,80 g |

#### Verlauf und Statistik

- Der Verlauf zeigt für jede Inventur das Datum, den betroffenen Kauf, die bisherige Menge, den Messwert und die Differenz.
- Korrekturen verändern den Bestand. Sie zählen weder als Verbrauch noch als Einkauf und erzeugen keinen Konsumtag. Die Reichweite berücksichtigt die neue Restmenge.
- Bisherige Schwundbuchungen bleiben mit ihren ursprünglichen Mengen, Daten und Kosten erhalten. Beim Update darf eine Differenz kein zweites Mal abgezogen werden.
- Auch bei gleicher Charge wird jeder Kauf einzeln gewogen. So bleibt der Restwert dem jeweiligen Einkaufspreis zugeordnet.

### Weitere Funktionen

- [x] **Bestandswarnungen** bei geringer Restmenge oder kurzer Reichweite anzeigen. Schwellenwerte in den Einstellungen festlegen.
- [x] **Schnellabzug rückgängig machen.** Direkt nach der Buchung 15 Sekunden lang „Rückgängig“ anbieten. Nur die gerade erstellte Buchung zurücknehmen und den Bestand des richtigen Kaufs wiederherstellen.
- [x] **Favoriten** in der Sortenübersicht anheften und wieder lösen.
- [x] **Mehrere Schnellabzüge** mit eigenen Mengen in den Einstellungen erlauben. Die bisherige Voreinstellung beim Update übernehmen.
- [x] **Uhrzeit** zusätzlich zum Buchungsdatum erfassen und im Verlauf anzeigen. Bei älteren Einträgen ohne Uhrzeit bleibt nur das Datum sichtbar.
- [x] **Lagerorte** optional in den Einstellungen aktivieren. Standardmäßig ist die Funktion ausgeschaltet. Erst nach Aktivierung lassen sich Gläser, Behälter oder andere Lagerorte zuordnen. Der Kaufort bleibt davon unabhängig. Beim Ausschalten vorhandene Zuordnungen erhalten.

## v0.9.0 – Persönliches Sortenbuch

Die bisherigen Sterne und Notizen pro Sorte und Charge bleiben erhalten. Eine Wunschliste ist nicht vorgesehen.

- [x] **Fotos** eigenen Sorten und einzelnen Chargen zuordnen. Jeweils ein Foto lässt sich speichern, ersetzen oder entfernen.
- [x] **Detailbewertungen** für Geschmack, Geruch, Qualität und Preis-Leistung ergänzen.
- [x] **Wirkung und Verträglichkeit** als persönliche Eindrücke festhalten.
- [x] **Eigene Tags** vergeben und die Sortenübersicht danach filtern.
- [x] **Wiederkauf** mit „Ja“, „Vielleicht“ oder „Nein“ vermerken.
- [x] **Chargenvergleich** für eine Sorte mit Kaufdatum, Preis pro Einheit, Bewertungen und Notizen anbieten. Auch aufgebrauchte Chargen einbeziehen.
- [x] **Sortenvergleich** für zwei oder mehr ausgewählte Sorten nebeneinander anzeigen.

## v0.10.0 – Statistiken und Budget

- [x] **Monatsvergleich** zwischen Kalendermonaten ergänzen. Der vorhandene Vergleich mit dem vorherigen gleich langen Zeitraum bleibt verfügbar.
- [x] **Jahresrückblick** mit Gesamtausgaben, Verbrauch und erfassten Sorten anzeigen.
- [x] **Monatsbudget** festlegen und verbleibenden Betrag anhand der Einkäufe anzeigen.
- [x] **Kosten pro Tag** als durchschnittliche Ausgaben im gewählten Zeitraum ausweisen.
- [x] **Preisentwicklung** je Sorte anhand der Einkaufspreise pro Gewichtseinheit darstellen.
- [x] **Konsumfreie Tage** als Anzahl, Anteil und zeitlichen Verlauf zeigen. Es zählen Tage ohne gebuchten Verbrauch ab Erfassungsbeginn.
- [x] **Herkunftsstatistik** mit Ausgaben und durchschnittlichen Bewertungen nach Kaufort ergänzen. Jede bewertete Sorte und Charge zählt einmal je Kaufort.
- [x] **Bestandsalter** für vorhandene Chargen nach Kaufdatum ausweisen. Bei Nachkäufen ältere Restmengen erkennbar lassen.

## v0.11.0 – Darstellung und Smartphone

- [x] **Design** pro Browser mit „Hell“, „Dunkel“ und „System“ auswählen.
- [x] **Installierbare Web-App (PWA)** mit App-Symbol, Startbild, eigenständiger Ansicht, Installationshilfe für iPhone und PC und einer Seite für Verbindungsfehler bereitstellen.

### Voraussetzungen und Tests für die optionale PWA

- [x] **Browserzugriff erhalten.** Auf PC und iPhone bleiben alle bisherigen Funktionen und die Designauswahl ohne Installation nutzbar. Sowohl reinen HTTP-Betrieb im Heimnetz als auch reinen HTTPS-Betrieb ohne offenen HTTP-Port unterstützen. Stashbook erzwingt keine Weiterleitung.
- [x] **HTTPS-Anbieter frei wählen.** Die PWA über eine vertrauenswürdige HTTPS-Adresse unterstützen. Tailscale Serve und ein eigener Reverse Proxy sind mögliche Beispiele. Stashbook setzt weder Tailscale noch einen bestimmten Anbieter voraus.
- [x] **Vor der Veröffentlichung prüfen.** Ohne Tailscale und ohne installierte PWA über HTTP und HTTPS jeweils Bestand öffnen, eine Testbuchung speichern, Statistiken aufrufen und Einstellungen ändern. Die PWA zusätzlich über HTTPS ohne Tailscale testen. Ein fehlender oder fehlerhafter Service Worker darf die Browsernutzung nicht blockieren.

Geprüft mit Chromium und WebKit im iPhone-Format, einschließlich HTTPS mit internem HTTP, fehlendem und fehlerhaftem Service Worker sowie Verbindungsabbruch und erneutem Laden. Chromium meldete keine Installationsfehler.

## v0.12.0 – Benutzerprofile mit optionaler PIN

### Einrichtung und Profilwechsel

- [x] **Profile optional aktivieren.** Ohne Aktivierung bleibt Stashbook nach dem Update wie bisher nutzbar. Das Hauptprofil übernimmt den bisherigen Bestand samt Verlauf, Sortenbuch, Fotos und Einstellungen.
- [x] **Weitere Profile anlegen und umbenennen.** Nur das Hauptprofil kann weitere Profile anlegen. Jedes startet mit leerem Bestand. Name, Farbe und optionales Profilbild lassen sich ändern.
- [x] **Profil öffnen und wechseln.** Hauptprofil und weitere Profile einzeln mit oder ohne PIN einrichten. Nur bei geschützten Profilen eine PIN abfragen. Das aktive Profil deutlich anzeigen. iPhone und PC behalten jeweils ihre eigene Auswahl.

### Persönliche Daten und Schutz

- [x] **Daten je Profil trennen.** Bestand, Buchungen, Chargen, Fotos, Bewertungen, Notizen, Favoriten, Statistiken, Budget, Warnungen und weitere persönliche Einstellungen gehören zum jeweiligen Profil. Der Sortenkatalog bleibt gemeinsam nutzbar.
- [x] **PIN festlegen, ändern und entfernen.** 4 bis 8 Ziffern zulassen, beim Ändern oder Entfernen die bisherige PIN abfragen, PINs nur als gesalzene Passwort-Hashes speichern und wiederholte Fehlversuche begrenzen.
- [x] **PIN zurücksetzen.** Nur das geschützte Hauptprofil kann die PIN weiterer Profile zurücksetzen. Die Haupt-PIN lässt sich über die Serverkonsole setzen und zurücksetzen. Die betroffenen Sitzungen werden gesperrt.
- [x] **Zur Profilauswahl zurückkehren** nach 5, 15 oder 30 Minuten Inaktivität. Standard sind 15 Minuten. Mit „Nie“ entfällt die automatische Rückkehr für das jeweilige Profil. Manuelles Sperren und Wechseln bleiben möglich.
- [x] **Weitere Profile löschen** nur mit ausdrücklicher Bestätigung und PIN, falls gesetzt. Ein offenes Hauptprofil darf geschützte Profile nicht löschen. Das Hauptprofil bleibt erhalten. Ist es das einzige Profil, lässt sich der Profilmodus ohne Verlust des Bestands ausschalten.
- [x] **Zugriffe auf dem Server prüfen.** Auch über direkte Links, Fotoaufrufe und Suchvorschläge dürfen keine fremden Daten sichtbar oder veränderbar sein. Nach einer Sperre oder einem Wechsel alte Formulare und Rückgängig-Aktionen abweisen.
- [x] **Parallele Nutzung testen.** Zwei Profile mit gleichnamigen Sorten, mehrere offene Tabs und gleichzeitige Nutzung auf iPhone und PC prüfen. Der normale Browserzugriff über HTTP und HTTPS bleibt unabhängig von Tailscale und der Web-App möglich.

Geprüft mit automatisierten Tests und in Chromium auf dem Desktop und im simulierten iPhone-Format.

## v1.0.0 – Zugriff, Sicherungen und Datenübernahme

- [x] Optionaler App-Schutz mit PIN oder Passwort, auch ohne Profile. Serverbefehl zum Zurücksetzen und Sperren offener Sitzungen.
- [x] Manuelle SQLite-Sicherungen mit Fotos, Download und Wiederherstellung aus dem Serververzeichnis. Automatische Sicherheitskopie vor dem Zurückspielen.
- [x] Automatische Sicherungen mit einstellbarem Intervall und Aufbewahrungsdauer.
- [x] CSV- und JSON-Exporte für Käufe und Verlauf des aktiven Profils.
- [x] Kaufimport aus CSV und JSON mit Vorschau, Fehlerprüfung und Erkennung möglicher Duplikate.
- [x] Versionsanzeige und manuelle Prüfung auf neue stabile GitHub-Tags.

### Installation und Dokumentation

- [x] GitHub-Kurzbeschreibung, Themen und [deutsche](README.md), [englische](README.en.md) und [spanische](README.es.md) Einstiegsseiten mit Installation, Funktionen und Screenshots.
- [x] GPL-3.0-only für den eigenen Code. [Fremdlizenzen und Quellen](docs/credits.md) dokumentiert.
- [x] Datenbankverwaltung und Statistik in eigene Module ausgelagert.
- [x] Docker-Image, Benutzer, Release-Workflow, Compose, Portainer, systemd und Update-Skript auf Stashbook umgestellt.
- [x] Neuinstallation mit individuellem Port getestet. Docker-Tests auf AMD64 und Build für ARM64.
- [x] Stashbook läuft erfolgreich über Portainer auf einem echten Gerät.
- [x] Installation mit systemd unter Ubuntu in WSL 2 geprüft. Die Dienstvorlage lief mit angepasstem Projektpfad und Port. Nach einem Prozessabbruch war Stashbook nach 3,7 Sekunden wieder erreichbar. Die Testbuchung blieb nach manuellem und automatischem Neustart erhalten.

## v1.0.1 – Einstellungen

- [x] Die Versionsnummer erscheint nur noch unten auf der Seite „Daten und Sicherheit“ bei der Updateprüfung.

## v1.1.0 – REST-API

- [x] [REST-API](docs/api.md) für Gesamtbestand, Reichweite und Warnungen bereitstellen und dokumentieren.
- [x] Leseschlüssel je Profil erstellen und widerrufen. Sortennamen und Einzelbestände nur auf Wunsch freigeben.

## v1.2.0 – Home Assistant und Bestandsübersicht

- [x] [Home Assistant](docs/home-assistant.md) anbinden. Integration als ZIP unter „Daten und Sicherheit“ anbieten und über die Home-Assistant-Oberfläche einrichten.
- [x] Gesamtbestand, Reichweite, Anzahl knapper Sorten und drei Warnsignale je Profil bereitstellen. Für alle sechs Sensoren genügt „Nur Status“.
- [x] Mit Home Assistant Core 2026.12.2 die Einrichtung, Profilprüfung, Aktualisierung, Ausfälle, Schlüsselwechsel und das Entladen der Integration prüfen.
- [x] **Heute verbraucht** zeigt den Verbrauch seit Mitternacht nach Gerätezeit. Alle fünf Kennzahlen teilen sich die gesamte Breite des Banners.

## v1.2.1 – Home Assistant und Installation

- [x] Bei neuen Einrichtungen nur Reichweite und Gesamtbestand aktivieren. Die vier zusätzlichen Entitäten bleiben optional. Bestehende Einstellungen bleiben erhalten.
- [x] Einrichtung der ZIP v1.2.0 mit Home Assistant Container und Stashbook auf demselben Raspberry Pi über Portainer erprobt.
- [x] [Compose-Vorlage](deploy/compose.ghcr.yaml) mit fertigem Image bereitstellen und die [Portainer-Installation](docs/portainer.md) in drei Sprachen dokumentieren.
- [x] Neuinstallation und Update von v1.2.0 mit einem gespeicherten Testeintrag auf AMD64 und ARM64 in GitHub Actions prüfen.

### Home Assistant Marketplace

- [x] [Integration 1.2.2](https://github.com/LoopyCGN/stashbook-home-assistant/releases/tag/1.2.2) separat veröffentlichen. [Installation per Link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration) und manueller ZIP-Download sind verfügbar.
- [x] HACS, Hassfest, Einrichtung mit Home Assistant Core 2026.12.2 und Installation über den Marketplace in einer Testumgebung prüfen.
- [x] [Katalogantrag](https://github.com/hacs/default/pull/16742) einreichen.
- [ ] Nach Aufnahme in den Katalog die Installation über die Suche ohne Direktlink testen.

### Praxistests nach v1.2

- [ ] Installation mit systemd auf einem Gerät mit nativem Linux prüfen.
- [ ] PWA auf einem echten iPhone installieren und über das App-Symbol starten.
- [ ] PWA auf einem PC installieren und über das App-Symbol starten.
- [ ] Profilwechsel, PIN und parallele Nutzung mit einem echten iPhone und einem PC prüfen.
