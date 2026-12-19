# Stashbook im Alltag

[Zur Übersicht und Installation](../README.md) · [Daten und Sicherheit](#daten-und-sicherheit)

## Sprache

Über das Sprachmenü oben rechts wechselst du zwischen Deutsch, Englisch und Spanisch.
Deutsch ist voreingestellt. Der Browser speichert die Auswahl für ein Jahr im Cookie
`stashbook_lang`. Die Sprache ist unabhängig vom Standort. Stashbook übersetzt die
Bedienoberfläche lokal und lässt eigene Einträge und Währungsbeträge unverändert.
Mengen und Preise akzeptieren sowohl Komma als auch Punkt als Dezimaltrennzeichen.
Das Eingabeformat nativer Datumsfelder richtet sich nach dem Browser.

## Einstellungen

Über das Zahnrad oben rechts oder direkt unter `/admin` öffnest du die Einstellungen.
Unter **Dieser Browser → Design** wählst du **Hell**, **Dunkel** oder **System**.
Standardmäßig folgt Stashbook dem Gerät und wechselt bei Bedarf automatisch.
Die Auswahl gilt sofort und wird im jeweiligen Browser gespeichert. Für unterschiedliche
Adressen, etwa HTTP im Heimnetz und HTTPS unterwegs, kannst du getrennte Designs wählen.

Die folgenden Vorgaben speichert Stashbook in der SQLite-Datenbank. Sie gelten
auf allen Geräten für das aktive Profil. Ohne Profilmodus teilen sich alle
Personen mit Zugriff auf Stashbook dieselben Daten und Einstellungen.

- **Währung** ist anfangs EUR. Ein Wechsel ändert nach Bestätigung die Währungsangabe für alle Käufe und Statistiken. Es gibt keine Umrechnung. Aus 15,00 € werden z. B. 15,00 $.
- **Gewichtseinheit** ist anfangs Gramm. Du kannst auch Milligramm oder Unzen wählen. Mengen und Preise pro Einheit werden passend angezeigt. Vorhandene Buchungen bleiben unverändert. Neue Mengen speichert Stashbook auf 1 mg gerundet.
- **Schnellabzüge** sind anfangs deaktiviert. Trage eine Menge mit Einheit ein. Über **Menge hinzufügen** kannst du weitere Mengen festlegen. Entferne alle Mengen oder leere alle Felder und speichere, um die Funktion auszuschalten.
- **Bestandswarnungen** sind optional. Du kannst eine Restmenge pro Sorte und eine Reichweite für den Gesamtbestand in Tagen festlegen. Bei Erreichen oder Unterschreiten der Grenze erscheint im Bestand ein Hinweis. Die Reichweite benötigt gebuchten Verbrauch im gewählten Zeitraum. Leere Felder deaktivieren die jeweilige Warnung.
- **Lagerorte** sind anfangs ausgeschaltet. Aktiviere **Lagerort pro Kauf anzeigen**, um beim Erfassen oder Bearbeiten eines Kaufs einen Ort einzutragen oder einen früheren Ort auszuwählen. Du kannst nach dem Lagerort aktiver Käufe suchen. Der Kaufort bleibt davon unabhängig. Beim Ausschalten bleiben bisherige Zuordnungen gespeichert.
- **Standardsprache** gilt für Browser ohne eigene Sprachauswahl.
- **Zeitraum für den Tagesverbrauch** bestimmt die Reichweite anhand der letzten 7, 14, 30 (Standard), 60 oder 90 Kalendertage. Bei kürzerer Historie zählen die Tage ab der ersten Buchung. Nur als Verbrauch gebuchte Abzüge gehen in den Durchschnitt ein.
- **Monatsbudget** ist zunächst deaktiviert. Trage unter **Reichweite und Statistik** einen positiven Betrag mit bis zu zwei Nachkommastellen ein. Das Budget gilt für jeden Kalendermonat. Leere das Feld zum Deaktivieren.
- **Startzeitraum der Statistik** legt fest, ob die Statistik mit 7 Tagen, 30 Tagen (Standard) oder der gesamten Historie öffnet.

Lade bereits geöffnete Buchungsformulare nach einer Änderung neu, damit sie die aktuellen Werte verwenden.

## Benutzerprofile mit optionaler PIN

Profile sind optional und liegen gemeinsam in einer SQLite-Datei. Der App-Schutz funktioniert auch ohne Profile.

1. Öffne **Einstellungen → Benutzerprofile**. Gib dem Hauptprofil einen Namen
   und wähle eine Farbe und bei Bedarf ein Profilbild. **Mit PIN schützen**
   ist zunächst ausgeschaltet. Wenn du es aktivierst, gib zweimal dieselbe
   PIN aus 4 bis 8 Ziffern ein. Mit **Profile aktivieren** übernimmst du alle
   bisherigen Daten in das Hauptprofil.
2. Unter **Weitere Profile → Profil anlegen** kannst du für jedes weitere
   Profil einzeln entscheiden, ob es eine PIN erhält. Hat das Hauptprofil
   eine PIN, bestätige damit die Erstellung. Jedes Profil startet mit eigenem leerem Bestand und
   eigenem Budget, Sortenbuch und Verlauf. Der Suchkatalog bleibt gemeinsam nutzbar.
3. Über **Profil wechseln** oder **Sperren & wechseln** gelangst du zur
   Profilauswahl. Nur bei geschützten Profilen wird die PIN abgefragt.
   Andere Browser und Geräte bleiben unabhängig. Auf einem gemeinsam genutzten
   Gerät vor der Übergabe sperren und separat geöffnete Fotos schließen.

**Ohne PIN** kann jeder mit Zugriff auf Stashbook das Profil öffnen und ändern.
Über den Namen im Kopfbereich kannst du die PIN nachträglich festlegen, ändern
oder entfernen. Zum Entfernen brauchst du die bisherige PIN und eine Bestätigung.
Unter **Zurück zur Profilauswahl nach** wählst du pro Profil **5**, **15**
(Standard) oder **30 Minuten Inaktivität** oder **Nie**. Mit **Nie** bleibt
das Profil bei Inaktivität geöffnet, solange die Sitzung gültig ist. Auf
gemeinsam genutzten Geräten solltest du ein geschütztes Profil vor der
Übergabe über **Sperren & wechseln** sperren.

Nach fünf
falschen PINs gilt eine Minute Wartezeit. Weitere Fehlversuche verlängern
die Pause bis auf eine Stunde. Eine PIN-Änderung sperrt dieses Profil auf
allen Geräten.

**Schutz anderer Profile.** Nur ein geschütztes Hauptprofil kann die PIN
anderer Profile zurücksetzen oder geschützte Profile löschen. Hat das Hauptprofil
keine PIN und ist bereits ein anderes Profil geschützt, muss die Haupt-PIN
über die Serverkonsole festgelegt werden. So kann sich niemand über das offene
Hauptprofil selbst Zugriff auf geschützte Daten verschaffen.

Weitere Profile lassen sich im jeweiligen Profil oder im Hauptprofil löschen.
Bestätige die Löschung ausdrücklich und gib die PIN des aktiven Profils ein,
falls gesetzt. Dabei gehen die zugehörigen Einträge und Fotos endgültig verloren.
Das Hauptprofil ist vor dem Löschen geschützt. Ist es das einzige Profil,
kannst du den Profilmodus nach Bestätigung und gegebenenfalls PIN-Eingabe wieder ausschalten.
Dann sind die bisherigen Daten erneut ohne PIN zugänglich.

**Haupt-PIN festlegen oder zurücksetzen.** Auf dem Server geht das über die Konsole.
Bei Docker führe im Container des Stashbook-Dienstes den folgenden Befehl aus.
Er fragt die neue PIN zweimal verdeckt ab.

```sh
flask --app app:create_app reset-main-pin
```

Bei lokaler Installation führe im Projektordner
`.venv/bin/flask --app app:create_app reset-main-pin` aus. Verwende dabei
denselben Datenbankpfad (`STASHBOOK_DB`) wie der laufende Dienst.

**Zugriffsschutz** gilt innerhalb der Anwendung. Die PIN verschlüsselt die
SQLite-Datei und ihre Sicherungen nicht. Schütze den Zugriff auf Server und
Sicherungen. Verwende für die PIN-Eingabe möglichst HTTPS. Über HTTP werden
PIN und Inhalte unverschlüsselt übertragen.

## Stashbook als App nutzen (optional)

Im Browser funktionieren Bestand, Buchungen, Statistiken und Einstellungen inklusive
Design über HTTP und HTTPS ohne Installation. Stashbook erzwingt keine Weiterleitung.
Du kannst bei deiner bisherigen HTTP-Adresse bleiben.

Für die Installation als Web-App (PWA) öffne Stashbook über eine HTTPS-Adresse mit
einem Zertifikat, dem dein Gerät vertraut. Die Anleitung findest du auch unter
**Einstellungen → Dieser Browser → Stashbook als App nutzen**.

- **iPhone** – In Safari auf **Teilen → Zum Home-Bildschirm** tippen, **Als Web-App öffnen** aktivieren und **Hinzufügen** wählen. [Anleitung von Apple](https://support.apple.com/de-de/guide/iphone/iph42ab2f3a7/ios)
- **PC** – In Chrome oder Edge **App installieren** wählen, wenn die Schaltfläche in den Einstellungen erscheint. Je nach Browser ist die Installation auch über die Adressleiste oder das Browsermenü möglich.

Über das App-Symbol öffnet sich Stashbook im eigenen Fenster. Deine Daten bleiben auf
dem Server. Ist er beim Öffnen nicht erreichbar, bietet die App nach erfolgreicher
Aktivierung des Service Workers **Erneut versuchen** an. Der Service Worker hält
keine Bestände oder Fotos offline vor und sendet keine Buchungen nachträglich ab.
Ohne Service Worker bleibt die normale Browsernutzung möglich.

### HTTPS auf dem Raspberry Pi

Du kannst einen eigenen Reverse Proxy mit einem vertrauenswürdigen Zertifikat
verwenden. Leite die gesamte Website ab `/` einschließlich `/sw.js` und `/static/`
intern an Stashbook weiter, zum Beispiel an `http://127.0.0.1:8080` auf demselben
Pi. Auch [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)
ist eine Möglichkeit, wenn du bereits Tailscale nutzt. Stashbook benötigt keinen
bestimmten Anbieter.

Der HTTP-Zugang im Heimnetz kann parallel bestehen bleiben. Wenn Geräte nur per
HTTPS zugreifen sollen, binde den HTTP-Dienst ausschließlich an die lokale
Adresse des Pi (`127.0.0.1`) und betreibe den Proxy auf demselben Gerät.

## Start auf dem Raspberry Pi

Im Projektordner unter Raspberry Pi OS:

```sh
sudo apt update
sudo apt install python3 python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/waitress-serve --listen=127.0.0.1:8080 --call app:create_app
```

Damit ist die App auf dem Pi unter `http://localhost:8080` erreichbar. Für den Zugriff vom Handy im eigenen Heimnetz kannst du Waitress stattdessen mit `--listen=0.0.0.0:8080` starten. Öffne dann `http://<IP-des-Pi>:8080`; die Adresse zeigt auf dem Pi `hostname -I` an.

**Beschränke den Zugriff auf vertrauenswürdige Geräte.** Waitress liefert hier HTTP aus. Ohne App-Schutz und ohne Profilmodus kann jedes Gerät mit Zugriff Einträge lesen und verändern. Gib den Dienst nicht öffentlich im Internet frei.

## Lokale WSL-Installation aktualisieren

Für den systemd-Benutzerdienst aus dem Git-Checkout in Ubuntu genügt dieser Befehl.

```sh
bash ~/stashbook/deploy/update-local.sh
```

Das Skript prüft den Arbeitsstand und holt `main` von GitHub. Bei einem neuen Stand sichert es die laufende SQLite-Datenbank im Datenordner, aktualisiert den Checkout und die Abhängigkeiten, führt die Tests aus und startet den Dienst neu. Es prüft anschließend die Startseite auf Port 8080.

## Dauerbetrieb mit systemd (WSL/Linux)

Für einen Neustart nach einem Prozessfehler kann die mitgelieferte User-Unit
`deploy/stashbook.service` verwendet werden. Sie bindet weiterhin nur an
`127.0.0.1` und verwendet standardmäßig die bestehende Datenbank in `instance/`.
Die Unit geht davon aus, dass das Projekt unter `~/stashbook` liegt. Beende
einen manuell gestarteten Waitress-Prozess vor dem ersten Dienststart, damit
Port 8080 frei ist.

```sh
mkdir -p ~/.config/systemd/user
cp deploy/stashbook.service ~/.config/systemd/user/
systemd-analyze --user verify ~/.config/systemd/user/stashbook.service
systemctl --user daemon-reload
systemctl --user enable --now stashbook.service
systemctl --user status stashbook.service
curl --fail http://127.0.0.1:8080/
```

Logs und Neustarts:

```sh
journalctl --user -u stashbook.service -f
systemctl --user restart stashbook.service
```

Mit diesen Befehlen entfernst du den systemd-Dienst, ohne deine Daten zu löschen.

```sh
systemctl --user disable --now stashbook.service
rm ~/.config/systemd/user/stashbook.service
systemctl --user daemon-reload
```

`Restart=always` startet einen unerwartet beendeten Waitress-Prozess neu,
solange die User-Systemd-Instanz läuft. Der Dienst allein hält WSL nicht am Leben.

### Windows mit WSL

Wenn `http://localhost:8080` nach dem Schließen des letzten WSL-Terminals
die Verbindung ablehnt, kannst du Stashbook in PowerShell für die aktuelle
Windows-Sitzung im Hintergrund starten. Die User-Unit muss bereits eingerichtet sein.

```powershell
Start-Process -FilePath wsl.exe -WindowStyle Hidden -ArgumentList '-d Ubuntu --exec /usr/bin/systemctl --user --wait start stashbook.service'
```

Der Befehl startet Ubuntu und wartet, solange der Dienst läuft. Danach kannst du
PowerShell schließen. Mit `wsl.exe -d Ubuntu --exec systemctl --user stop stashbook.service`
beendest du Dienst und Wartesitzung. Nach einem Windows-Neustart oder dem Beenden
von WSL kannst du den Startbefehl erneut ausführen.

## Verwendung

**Heute verbraucht** zeigt die Summe aller Verbrauchsbuchungen des aktiven Profils für den heutigen Kalendertag. Maßgeblich ist das Buchungsdatum. Inventuren und frühere Schwundbuchungen zählen nicht mit.

Die Startseite zeigt den Gesamtbestand und alle gespeicherten Sorten. Unter **Sorten durchsuchen** kannst du nach Name oder Sortentyp suchen. Mit **Verfügbar**, **Archiv** und **Alle** grenzt du die Liste ein. Über die Stecknadel neben dem Sortennamen heftest du Favoriten oben an. Ein erneuter Klick löst die Sorte. Die gewählte Sortierung gilt innerhalb beider Gruppen. Pro Sorte siehst du die Restmenge, aktive Käufe und zugeordnete aktive Chargen sowie den letzten Kauf. THC, CBD und Preis pro Einheit beziehen sich auf Käufe mit Restbestand. Bei unterschiedlichen Werten erscheint eine Spanne.

1. Wähle **Kauf erfassen**. Tippe den Sortennamen ein und wähle einen Vorschlag aus deinem Bestand oder dem lokalen Katalog. Einen neuen Namen kannst du direkt eintragen. Für einen weiteren Kauf derselben Sorte öffnest du den Sortennamen und wählst **Kauf hinzufügen**. Die Sorte ist dann vorausgewählt.
2. Trage Menge, Preis pro Einheit und Kaufdatum ein. Für den optionalen Kaufort kannst du einen früheren Ort auswählen oder **Neuen Kaufort eingeben** wählen. Das geht auch beim Bearbeiten. Wähle **Kauf speichern**. Der Gesamtpreis wird aus Menge × Einzelpreis berechnet und auf Cent gerundet. Mehrere Käufe derselben Sorte bleiben getrennt.
3. Wähle **Abziehen** in der Übersicht oder in den Sortendetails. Bei mehreren Käufen mit Restbestand wählst du den passenden Kauf. Gib die verbrauchte Menge und das Datum an. Der Abzug darf den Restbestand dieses Kaufs nicht überschreiten.
4. Bei eingerichtetem **Schnellabzug** bucht die Schaltfläche mit Blitz und Menge den Verbrauch für heute. Bei einem aktiven Kauf buchst du die erste Menge direkt. Der Pfeil daneben öffnet die weiteren Mengen. Bei mehreren aktiven Käufen wählst du die Menge beim passenden Kauf. In den Sortendetails kannst du auch direkt beim Kauf abziehen. Mit **Rückgängig** kannst du den Schnellabzug innerhalb von 15 Sekunden zurücknehmen. Später öffnest du **Verlauf → Bearbeiten**.
5. Öffne für eine **Inventur** die Sorte und wähle beim passenden Kauf **Inventur**. Gib den gewogenen Rest ein, prüfe die Differenz und wähle **Bestand übernehmen**. Bei 2,65 g im Bestand und 2,42 g auf der Waage speichert Stashbook eine Korrektur von −0,23 g. Bei gleichem Gewicht entfällt die Buchung. Mit 0 markierst du den Kauf als aufgebraucht. Über **Verwaltung → Käufe bearbeiten** kannst du auch aufgebrauchte Käufe neu wiegen.

Bei neuen Käufen und Abzügen schlägt der Browser die aktuelle **Uhrzeit** vor. Du kannst sie ändern oder leer lassen. Wenn du das Datum änderst, entfällt der automatische Vorschlag. Schnellabzüge und Inventuren erhalten die aktuelle Uhrzeit. Der Verlauf zeigt Einträge mit Uhrzeit innerhalb eines Tages absteigend an. Für ältere Buchungen bleibt das Datum ohne Uhrzeit erhalten.

Jeder Kauf wird einzeln gewogen, auch innerhalb einer Charge. Für den Restwert zählt der jeweilige Einkaufspreis. Die Inventur ersetzt die Auswahl „Schwund“ beim Abziehen. Frühere Schwundbuchungen bleiben im Verlauf erhalten. Eine Inventur ändert den Bestand und die Reichweite. Verbrauch, Konsumtage und Ausgaben bleiben unverändert.

Ein Klick auf den Sortennamen öffnet die Käufe und Chargen. Auch aufgebrauchte Käufe bleiben dort sichtbar. Unter **Sorte und Chargen verwalten** kannst du den Namen und den Sortentyp ändern. Die zugehörigen Buchungen bleiben der Sorte zugeordnet. Eine Sorte ohne Käufe findest du unter **Alle**. Dort kannst du sie in den Sortendetails nach Bestätigung löschen. Der freiwillige Sortentyp (Indica, Sativa, Hybrid oder unbekannt) ist ein Produktlabel.

Öffne in den Sortendetails die gewünschte Charge oder **Ohne Charge**. Über **Kauf bearbeiten** kannst du Menge, Preis, Kaufort und Datum korrigieren.
Lässt du den neuen Einzelpreis leer, bleibt der gespeicherte Gesamtpreis erhalten.
Beim bestätigten Löschen eines Kaufs werden auch seine Abzüge und Inventuren gelöscht.
Einzelne Abzüge lassen sich unter **Verlauf → Bearbeiten** ändern oder löschen. Beim Löschen geht die Menge zurück in den Bestand des ursprünglichen Kaufs.
Änderungen und Löschungen fließen auch rückwirkend in die Statistik ein.

### Persönliches Sortenbuch

Wähle **☆ Bewerten** unter dem Sortennamen oder klicke auf die vorhandenen Sterne. Vergib für die Sorte und für jede Charge unabhängig voneinander 0,5 bis 5 Sterne. Die linke Hälfte eines Sterns zählt einen halben Punkt, die rechte einen ganzen. Für 3,5 Sterne tippst du auf die linke Hälfte des vierten Sterns. Du kannst zusätzlich oder allein eine Notiz mit bis zu 240 Zeichen hinterlegen. Über **×** neben den Sternen setzt du die Auswahl zurück. Unter **Details und Foto** findest du weitere optionale Felder.

- Bewerte **Geschmack**, **Geruch**, **Qualität** und **Preis-Leistung** jeweils mit 0,5 bis 5 Sternen. Die Gesamtbewertung bleibt unabhängig davon.
- Halte **Wirkung** und **Verträglichkeit** als persönliche Eindrücke mit jeweils bis zu 240 Zeichen fest. Bei **Wiederkauf** kannst du Ja, Vielleicht oder Nein wählen. Ein Strich lässt die Auswahl offen.
- Trage bei der Sorte eigene **Tags** mit Kommas getrennt ein, zusammen bis zu 240 Zeichen. In der Bestandsübersicht kannst du über **Alle Tags** nach einem dieser Begriffe filtern oder in der Suche danach suchen. Groß- und Kleinschreibung spielen beim Filtern keine Rolle.
- Wähle je Sorte und Charge ein **Foto** aus. Möglich sind JPEG, PNG oder WebP mit bis zu 10 MiB und 25 Megapixeln pro Bild. Pro Speichervorgang stehen insgesamt 24 MiB zur Verfügung. Stashbook speichert das Bild lokal als JPEG mit höchstens 1600 Pixeln an der längeren Seite und entfernt die Metadaten. Über das Vorschaubild öffnest du die größere Ansicht.

Übernimm deine Änderungen mit **Bewertungen speichern**. Um eine Bewertung zu löschen, entferne alle Sterne, leere die Textfelder und setze die Auswahlen zurück. Ein vorhandenes Foto bleibt erhalten, bis du es ersetzt oder vor dem Speichern **Foto entfernen** ankreuzt.

Die Übersicht zeigt die Sortenbewertung und den Durchschnitt der bewerteten Chargen getrennt an. Jede Charge zählt einmal, auch wenn sie in mehreren Käufen vorkommt. Du kannst nach beiden Werten sortieren. Im Archiv bleiben die Bewertungen erhalten. Pro Sorte und Charge siehst du den aktuellen Eintrag mit dem Datum der letzten Änderung. Alle Personen mit Zugriff auf dieselbe Stashbook-Instanz teilen diese Bewertungen.

### Sorten und Chargen vergleichen

Öffne im Bestand **Sorten vergleichen**, markiere mindestens zwei Sorten und wähle **Vergleichen**. Die Auswahl bleibt beim Wechsel zwischen **Verfügbar**, **Archiv** und **Alle** erhalten. Die Tabelle zeigt unter anderem die persönlichen Bewertungen, die Restmenge und den Preis pro Einheit beim jeweils letzten Kauf.

Öffne eine Sorte und wähle **Chargen vergleichen**. Jede Charge hat eine eigene Spalte, auch wenn sie aufgebraucht ist. Für Nachkäufe siehst du alle Kaufdaten mit dem jeweiligen Preis pro Einheit. Auf kleinen Bildschirmen kannst du die Tabelle seitlich verschieben.

### Chargen

Jeder neue Kauf erhält automatisch eine eigene Charge mit einer freien Nummer pro Sorte (001, 002, …). Gibt es schon Chargen für die gewählte Sorte, kannst du **Bestehende Charge übernehmen** ankreuzen. Die zuletzt gekaufte Charge ist vorausgewählt. Die Liste zeigt die Nummer und das letzte Kaufdatum. Mehrere Käufe derselben Charge teilen sich Bewertung, Notiz und THC/CBD-Werte. Menge, Preis, Kaufort und Abzüge bleiben pro Kauf getrennt.

Unter **Charge und Wirkstoffe** kannst du auch eine eigene Nummer von der Packung eintragen. Eine bereits vergebene Nummer derselben Sorte ordnet den Kauf dieser Charge zu. Ältere Käufe bleiben unverändert. Für einen aktiven Kauf ohne Charge kannst du im Bestand über **Charge anlegen** eine Nummer vergeben lassen.

Im Sorten-Pop-up steht die verfügbare Menge pro Charge. Klappe eine Charge auf, um ihre einzelnen Käufe zu sehen. Käufe ohne Zuordnung stehen unter **Ohne Charge**, leere Käufe unter **Aufgebrauchte Käufe**. Unter **Sorte und Chargen verwalten** änderst du gemeinsame Packungswerte; über **Charge zuordnen** am einzelnen Kauf änderst oder entfernst du die Zuordnung. Bestehende Kaufwerte bleiben erhalten und werden angezeigt, wenn die zugeordnete Charge keinen entsprechenden Wert hat.

### Statistiken und Budget

Wähle die letzten **7 Tage**, **30 Tage**, **Gesamt** oder einen **eigenen Zeitraum**. Die Auswahl gilt für die ersten vier Reiter. Ausgaben zählen am Kaufdatum, Verbrauch und früherer Schwund am Abzugsdatum. Die Kosten einer verbrauchten Menge ergeben sich aus dem Preis des jeweiligen Kaufs.

- **Übersicht** zeigt Verbrauch, Reichweite, den Buchungsverlauf und den Vergleich mit dem vorherigen gleich langen Zeitraum, sobald beide Zeiträume vollständig erfasst sind. Bestand und Reichweite beziehen sich auf heute.
- **Konsum** zeigt neben Kalender und Wochentagen die Anzahl und den Anteil konsumfreier Tage. Als konsumfrei zählt ein Tag ohne gebuchten Verbrauch ab dem ersten Kauf oder Abzug. Fehlende Einträge können den Wert erhöhen. Mehrere Verbrauchsbuchungen am selben Tag zählen als ein Konsumtag. Inventuren und Schwund erzeugen keinen Konsumtag. Wähle im Diagramm Tage, Wochen oder Monate und tippe auf einen Balken für die jeweiligen Zahlen.
- **Sorten** zeigt den Verbrauch nach Sorte und aktuell hinterlegtem Sortentyp. Unter **Preisentwicklung** kannst du für jede Sorte die einzelnen Einkaufspreise pro eingestellter Gewichtseinheit aufklappen. **Bestandsalter** zeigt alle heutigen Restmengen ab dem jeweiligen Kaufdatum, unabhängig vom ausgewählten Zeitraum. Bei Nachkäufen derselben Charge bleibt jede Restmenge einzeln sichtbar.
- **Finanzen** zeigt die Ausgaben, geteilt durch alle Kalendertage des gewählten Zeitraums, als **Kosten pro Tag**. In der Aufschlüsselung nach Kaufort zählt jede bewertete Sorte und jede bewertete Charge einmal je Ort. Bei Käufen derselben Charge an zwei Orten fließt ihre Bewertung an beiden Orten ein. Die Ausgaben werden dem jeweiligen Kauf zugeordnet. Einträge ohne Sterne bleiben beim Durchschnitt außen vor.
- **Rückblick** vergleicht zwei frei gewählte Kalendermonate. Die Änderung ergibt sich aus dem Vergleichsmonat abzüglich des Ausgangsmonats. Im Jahresrückblick siehst du Ausgaben, Verbrauch und alle im Jahr gekauften oder verbrauchten Sorten. Jede Sorte zählt pro Monat und im Jahr jeweils einmal. Der laufende Monat und das laufende Jahr reichen bis heute.

Das optionale **Monatsbudget** in Übersicht und Finanzen berücksichtigt alle Einkäufe seit dem ersten Tag des laufenden Monats bis heute. Die Anzeige bleibt beim Wechsel des Statistikzeitraums gleich. Bei 100 € Budget und 115 € Ausgaben zeigt Stashbook 15 € über Budget an. Zum Monatswechsel beginnt die Rechnung wieder mit dem vollen Budget.

### Sorten und Apothekenprodukte suchen

Im Kaufdialog erscheinen beim Tippen zuerst vorhandene Sorten, dann lokale Katalogtreffer. Suche nach Name, Variante oder Züchter. Prüfe bei gleichnamigen Treffern den Züchter und die Katalogwerte. Wähle einen Treffer per Klick oder mit Pfeiltasten und Enter. Das Feld **Sortentyp** zeigt die automatische Zuordnung. Du kannst sie von Hand ändern oder einen eigenen Sortennamen eintragen.

Öffne im Bestand eine Sorte und wähle **Sorteninfos**. Das lokale Profil zeigt je nach Datenlage Züchter, Typ, Indica-/Sativa-Anteile, Kreuzung, Aromen, Terpene und THC-/CBD-Spannen. Unter **Profil auswählen** oder **Profil ändern** kannst du einen Katalogeintrag mit der Sorte verbinden. Der Bestandsname, die Buchungen und ein bereits gesetzter Typ bleiben erhalten. Einen abweichenden Katalogtyp kannst du separat für die Statistik übernehmen. Pro Sorte ist ein Profil möglich. Ein ausdrücklich zugeordnetes Profil bleibt beim Umbenennen verknüpft.

Erst **Online bei CannaLib suchen** sendet den Sortennamen an CannaLib. Bei leerem Ergebnis, Zeitüberschreitung oder ausgeschöpftem Kontingent durchsucht die App den mitgelieferten CI-Katalog. Antworten von CannaLib bleiben nur in der geöffneten Ansicht. Die Profilsuche und die Bestandsverwaltung funktionieren offline.

Für das persönliche CannaLib-Kontingent in Portainer beim Stashbook-Stack unter **Environment variables** den Wert für `CANNALIB_API_KEY` setzen. Beide Compose-Vorlagen reichen die Variable an den Container weiter. Bei einem bestehenden Stack die aktualisierte Vorlage übernehmen und **Update the stack** wählen. Nach einem Schlüsselwechsel den Stack erneut aktualisieren, damit der Container die neue Umgebung erhält.

Stashbook verwendet zuerst den Schlüssel aus der Prozessumgebung. Alternativ liest es bei der Suche die Datei `instance/cannalib.key` (nur für den Dienstbenutzer lesbar). Ohne Schlüssel gilt das anonyme Kontingent. [API und Limits](https://cannalib.org/api/)

Für neue Sorten hat der manuell gewählte Typ Vorrang vor dem Katalogtyp. Bei freier Eingabe sucht Stashbook nach dem exakten Namen im CI-Katalog und bei fehlendem Treffer in den übrigen lokalen Listen. Bei mehreren CI-Treffern wird nur ein übereinstimmender bekannter Typ übernommen. Eine konkrete Variante muss dann von Hand ausgewählt werden. Dominante Hybride zählen in der Statistik als Hybrid. Die angezeigten Katalogwerte sind Orientierungswerte. THC und CBD am Kauf und an der Charge bleiben für eigene Packungsangaben reserviert.

Der lokale Katalog enthält eine Spaltenauswahl aus der [Cannabis Intelligence Database von Shannon Goddard](https://github.com/Shannon-Goddard/ci-strains-pro/blob/80fbe5d40fac8dda5120f50b946f069c4961f253/raw-data.csv), lizenziert unter [CC BY 4.0](../data/CI-Strains-Pro-LICENSE.md). Importiert wurden ID, Anzeigename, Variante, Züchter, Typangaben, Indica-/Sativa-Anteile, THC-/CBD-Grenzen, Elternsorten, Aromen und Terpene. Lange oder offensichtlich fehlerhafte Texte wurden gefiltert, die Elternnamen als Kreuzung zusammengefasst. Die lokale Datei verwendet UTF-8 mit Ersatzzeichen für ungültige Zeichen im Original.

- **Allgemeine Sorten:** `data/kushy.csv` enthält 9.523 Einträge mit ID, Name und, soweit vorhanden, Typ, Züchter und Aromen aus dem [Kushy-Strain-Datensatz vom 14.11.2017](https://github.com/kushyapp/cannabis-dataset/blob/8b807c3dfc0aaa1e217fba4924b26ded0774d5aa/Dataset/Strains/strains-kushy_api.2017-11-14.csv). Neuere Sorten können fehlen. Lizenz: [MIT](../data/Kushy-LICENSE.txt).
- **Deutsche Apothekenprodukte:** `data/apothekenprodukte.csv` ist eine kleine, redaktionelle Startliste, kein vollständiger oder tagesaktueller Katalog. Handelsnamen werden separat von allgemeinen Sortennamen geführt. Die Namen und zugehörigen Sorten der Bedrocan-Produkte stammen aus der [deutschsprachigen Produktübersicht des Herstellers](https://bedrocan.com/de/cannabis-produkte/cannabisblueten/). Die Typangaben stammen aus den [Produktangaben von Bedrocan](https://bedrocan.com/nl/contact/veelgestelde-vragen/). Es werden keine Verfügbarkeiten oder Preise aus Apotheken importiert.

Fehlt ein Name, kannst du ihn direkt in Stashbook selbst eintragen. Für mehrere eigene Suchtreffer legst du eine UTF-8-CSV mit `id,name,aliases` an. Verwende pro Zeile eine eindeutige, stabile ID (z. B. `mein-produkt-1`), den Packungsnamen sowie optional weitere Schreibweisen, getrennt durch `|`. Weitere optionale Spalten sind `strain_type` (`indica`, `sativa`, `hybrid`), `variant`, `breeder` und `flavors`. Starte Stashbook dann wie oben, aber mit vorangestelltem `STASHBOOK_PHARMACY_CSV=/absoluter/pfad/produkte.csv`.

## Daten und Sicherheit

Öffne **Einstellungen → Daten und Sicherheit**. Export und Import betreffen nur dein aktives Profil. App-Schutz, Sicherungen und Updateprüfung stehen im Einzelbetrieb und im Hauptprofil zur Verfügung. Sind weitere Profile geschützt, braucht auch das Hauptprofil für die Serververwaltung eine PIN.

### App-Schutz

Du kannst eine App-PIN mit 4 bis 8 Ziffern oder ein Passwort mit 10 bis 128 Zeichen wählen. Ein langes, eindeutiges Passwort ist für gemeinsam erreichbare Installationen sinnvoll. Nach einer Änderung müssen sich alle Geräte neu anmelden. Nach fünf Fehlversuchen beginnt eine Wartezeit. Die Anmeldung gilt bis zu zwölf Stunden. Über **App sperren** meldest du das Gerät früher ab. Auch bei der Profileinstellung **Nie** gilt die Laufzeit des App-Schutzes.

Das gemeinsame Passwort ersetzt keine individuelle Profil-PIN. Beide Abfragen können aufeinanderfolgen. Ohne eingerichteten Schutz kann jede Person mit Zugriff auf die App die erste Einrichtung durchführen. Richte den Schutz deshalb vor der Freigabe im Netzwerk ein. Das Passwort schützt den Zugriff über die App. Die Datenbank und Sicherungen bleiben unverschlüsselt.

Hast du das gemeinsame Passwort vergessen, setze es auf dem Server neu. Für die Haupt-PIN gibt es separat `reset-main-pin`.

```sh
docker compose -p stashbook exec stashbook flask --app app:create_app reset-app-password
```

Ohne Docker verwende `.venv/bin/flask --app app:create_app reset-app-password` mit derselben Datenbank wie der Dienst. In Portainer führe `flask --app app:create_app reset-app-password` in der Containerkonsole aus.

### REST-API

Unter **Einstellungen → Daten und Sicherheit → REST-API** erstellst und widerrufst du Leseschlüssel für das aktuelle Profil. Für Bestandswarnungen genügt **Nur Status**. Die [API-Anleitung](api.md) erklärt die Freigabe einzelner Sorten, die Abfragen und die Bedeutung der Warnungen.

Die Schlüssel funktionieren auch bei gesperrter App. Änderungen an der Profil-PIN widerrufen die Schlüssel dieses Profils. Ein Wechsel des Profilmodus, Änderungen am App-Schutz und die Wiederherstellung einer Sicherung widerrufen alle Schlüssel. Stashbook entfernt die Schlüssel aus den über die App erstellten Sicherungen.

### Home Assistant

Ab v1.2 findest du unter **REST-API → Home Assistant** die Integration als ZIP-Datei. Für **Reichweite**, **Gesamtbestand** und die vier optionalen Entitäten genügt ein Schlüssel für **Nur Status**. Die [Anleitung für Home Assistant](home-assistant.md) erklärt Installation, Warnungen und Schlüsselwechsel.

### Sichern und wiederherstellen

- **Sichern und herunterladen** legt eine geprüfte SQLite-Kopie auf dem Server an und bietet sie zum Herunterladen an. Sie umfasst alle Profile mit PIN-Hashes, Profilbildern, Einkäufen, Verlauf, Einstellungen und Fotos. Sitzungstoken und Rückgängig-Aktionen werden entfernt. Bewahre mindestens eine Kopie geschützt außerhalb des Servers auf.
- **Automatische Sicherungen** sind zunächst deaktiviert. Wähle ein Intervall von 1, 3, 7, 14 oder 30 Tagen und eine Aufbewahrung von 7 bis 365 Tagen. Die Aufbewahrung muss mindestens dem Intervall entsprechen. Der laufende Dienst prüft beim Start, nach einer Änderung und danach stündlich, ob eine Sicherung fällig ist. Nur automatische Sicherungen werden nach Ablauf entfernt.
- **Wiederherstellen** zeigt die Sicherungen im Datenordner des Servers mit UTC-Zeit an. Wähle eine Kopie und bestätige den Austausch aller Profile. Bei aktivem Schutz sind die zugehörigen Zugangsdaten erforderlich. Die App prüft die Sicherung und legt vorher eine weitere Kopie an. Bei Erfolg gelten die wiederhergestellten Profil-PINs. App-Schutz und Zeitplan des laufenden Servers bleiben bestehen. Die Sitzungen werden beendet. Halte währenddessen andere Geräte von der App fern.

Die Sicherungen liegen neben der aktiven Datenbank unter `backups/<Dateiname ohne Endung>/`, bei einer neuen Docker-Installation in `/app/instance/backups/stashbook/`. Manuelle Sicherungen und Kopien vor dem Zurückspielen bleiben dort, bis du sie auf dem Server entfernst. Überwache den freien Speicher. Die App akzeptiert keine beliebigen SQLite-Uploads.

**Wiederherstellung nach einem Serverausfall.** Stoppe den Dienst. Bewahre den bisherigen Datenordner einschließlich eventueller `-wal`- und `-shm`-Dateien separat auf. Lege eine vertrauenswürdige eigene SQLite-Sicherung unter dem aktiven Datenbanknamen in einem leeren Ersatzordner ab. Übernimm die Dateirechte des Dienstes, im Container UID/GID 10001. Starte die passende Version, kontrolliere Profile, Fotos und Bestand. Bei diesem vollständigen Dateiaustausch gelten auch der App-Schutz und der Zeitplan aus der Sicherung. Eigene Produktlisten, externe Schlüssel und `.env` musst du separat sichern.

**Manuelle Alternative mit SQLite.** Unter Linux erstellt das Programm `sqlite3` eine konsistente Kopie aus dem Projektordner. Lege das Ziel außerhalb des Repositorys ab.

```sh
umask 077
sqlite3 -readonly instance/stashbook.sqlite3 ".backup '$HOME/stashbook-$(date +%Y%m%d-%H%M%S).sqlite3'"
```

### Käufe importieren

Die Exporte liefern Käufe und Abzüge einschließlich Inventuren in zwei getrennten Dateien pro Profil. Das Kauf-CSV lässt sich direkt wieder einlesen. Beim JSON-Import wird eine Liste von Objekten mit denselben Feldnamen erwartet. Nutze UTF-8 und bei CSV ein Komma als Trennzeichen. Pro Datei sind 1 bis 1.000 Einträge und höchstens 1 MiB möglich.

```csv
strain,purchased_on,amount_mg,price_cents,currency,shop,batch,thc_bp,cbd_bp,storage,booked_at,strain_type
Lemon Grove,2026-01-03,4250,3020,EUR,Sol,B-07,1800,90,A,13:45,hybrid
```

Die ersten vier Felder sind Pflicht. Das Beispiel bedeutet 4,25 g zum Gesamtpreis von 30,20 Euro. Mengen sind ganze Milligramm, Preise Hundertstel der eingestellten Währung. Eine mitgelieferte Währung muss mit dem Profil übereinstimmen. `thc_bp` und `cbd_bp` verwenden Hundertstel Prozent. Erlaubte Typen sind `indica`, `sativa`, `hybrid` und `unknown`. Bestehende Sorten behalten ihren Typ.

Die Vorschau überspringt ungültige Zeilen, widersprüchliche Chargenwerte und mögliche Duplikate. Bei gleichem Sortennamen, Datum, Menge, Preis, Kaufort, Charge und Uhrzeit gilt ein Kauf als möglicher Doppelgänger. Prüfe insbesondere gleichartige Käufe ohne Uhrzeit. Erst **Gültige Käufe übernehmen** schreibt die angezeigten gültigen Zeilen. Die Vorschau gilt zehn Minuten. Abzüge und Inventuren werden bei diesem Import nicht übertragen. Eine vollständige Sicherung enthält auch Abzüge, Inventuren und Fotos.

### Version und Tests

Die Versionsnummer findest du in den Einstellungen. **Nach Updates suchen** fragt einmalig die öffentlichen GitHub-Tags ab. Bei fehlendem Zugriff bleibt der Versionsstand unbekannt. Die Anwendung installiert keine Updates selbst. Sichere vor jeder Aktualisierung die Datenbank.

```sh
.venv/bin/python -m unittest discover -s tests -v
```
