# Stashbook REST-API v1

Ab Stashbook v1.1 kann eine Anwendung den Bestand eines Profils lesen. Für eine Warnung bei knappen Vorräten reicht ein Schlüssel mit **Nur Status**. Die API kann keine Buchungen erstellen oder ändern.

## Schlüssel einrichten

1. Öffne das gewünschte Profil und gehe zu **Einstellungen → Daten und Sicherheit → REST-API**.
2. Wähle **Neuer API-Schlüssel** und vergib einen eindeutigen Namen, etwa „Wohnzimmer“. Verwende für jede Anwendung einen eigenen Schlüssel.
3. Für Einzelbestände aktiviere **Zusätzlich Sortennamen und Restmengen je Sorte freigeben**. Standardmäßig bleibt das Feld leer.
4. Bestätige gegebenenfalls den App-Schutz und die Profil-PIN. Wähle **Schlüssel erstellen**, kopiere den einmal angezeigten Wert und speichere ihn in der Zielanwendung. Schließe die Anzeige mit **Fertig**.

Ohne App-Schutz und ohne Profil-PIN kann jede Person mit Zugang zum Profil auch Schlüssel anlegen. Richte den gewünschten Schutz vor der Freigabe ein. Nutze HTTPS im Netzwerk. Sende den Schlüssel nur im Header `Authorization: Bearer <Schlüssel>`. Browser-Cookies und URL-Parameter gewähren keinen API-Zugriff.

## Erste Abfrage

Dieses Bash-Beispiel fragt eine lokale Installation auf demselben Rechner ab. Ersetze bei einem anderen Server die Basisadresse durch seine HTTPS-Adresse. Die verdeckte Eingabe hält den Schlüssel aus der Shell-Historie heraus.

```bash
base='http://127.0.0.1:8080'
read -rs -p 'Stashbook-Schlüssel eingeben ' key
echo
printf 'Authorization: Bearer %s\n' "$key" | curl -sS -H @- "$base/api/v1/status"
unset key
```

### `GET /api/v1/status`

Die Antwort enthält keine Profil- oder Sortennamen. Mengen sind immer ganze Milligramm, auch bei einer Anzeige in Gramm oder Unzen.

Seit v1.2 enthält die erfolgreiche Antwort zusätzlich den HTTP-Header `X-Stashbook-Profile`. Die zufällige Kennung aus 32 hexadezimalen Zeichen bleibt beim Schlüsselwechsel gleich. Die [Home-Assistant-Integration](home-assistant.md) ordnet damit Messwerte dem richtigen Profil zu. Der JSON-Inhalt bleibt mit v1.1 kompatibel.

```json
{
  "total_mg": 4250,
  "coverage_days": 8,
  "warning_mg": 1000,
  "warning_days": 5,
  "low_stock": true,
  "low_stock_count": 1,
  "low_coverage": false
}
```

| Feld | Bedeutung |
| --- | --- |
| `total_mg` | Restmenge aller Sorten nach Abzügen und Inventuren. |
| `coverage_days` | Ganze verbleibende Tage anhand des Verbrauchs im eingestellten Zeitraum. Ohne Verbrauch ist der Wert `null`. |
| `warning_mg` | Warnschwelle **je Sorte**. Bei deaktivierter Warnung `null`. |
| `warning_days` | Warnschwelle für die gesamte Reichweite. Bei deaktivierter Warnung `null`. |
| `low_stock` | `true`, wenn mindestens eine Sorte noch vorhanden ist und höchstens die eingestellte Restmenge hat. |
| `low_stock_count` | Anzahl dieser Sorten. Aufgebrauchte Sorten zählen nicht mit. |
| `low_coverage` | `true`, wenn die berechenbare Reichweite höchstens der eingestellten Tagesgrenze entspricht. |

Im Beispiel löst eine Sorte die Mengenwarnung aus, obwohl insgesamt noch 4,25 g vorhanden sind. Für eine Meldung bei vollständig leerem Bestand prüfe zusätzlich `total_mg == 0`.

### `GET /api/v1/strains`

Dieser Aufruf erfordert die zusätzliche Freigabe für Sorten. Er liefert alle Sorten des Profils einschließlich aufgebrauchter Sorten. Mehrere Käufe derselben Sorte sind zusammengefasst. Ohne Sorten ist `strains` eine leere Liste.

```json
{
  "strains": [
    {"id": 1, "name": "Fern", "remaining_mg": 750, "low_stock": true},
    {"id": 2, "name": "Mint", "remaining_mg": 3500, "low_stock": false}
  ]
}
```

## Fehler und Widerruf

Bei Erfolg liefert die API HTTP 200 und JSON. Behandle fehlgeschlagene Abfragen als unbekannten Zustand. Sonst kann ein Verbindungsfehler eine falsche Bestandswarnung auslösen.

| HTTP | JSON-Feld `error` | Abhilfe |
| --- | --- | --- |
| 401 | `unauthorized` | Bearer-Header prüfen. Bei verlorenem oder widerrufenem Schlüssel einen neuen erstellen. |
| 403 | `insufficient_scope` | Für Einzelbestände einen Schlüssel mit Sortenfreigabe verwenden. |
| 404 | `not_found` | Versionspräfix und Pfad prüfen. |
| 405 | `method_not_allowed` | Zum Abrufen `GET` verwenden. |

Schlüssel bleiben bei Abmeldung, App-Sperre und Serverneustart gültig. Klappe unter **REST-API** den Namen auf und wähle **Schlüssel widerrufen**, um den Zugriff zu beenden. Verlorene Schlüssel lassen sich nicht erneut anzeigen. In der Datenbank liegt nur ein Hash des geheimen Werts.

Eine Änderung der Profil-PIN oder das Löschen eines Profils entfernt dessen Schlüssel. Änderungen am App-Schutz, das Ein- oder Ausschalten des Profilmodus und eine Wiederherstellung über Stashbook entfernen alle Schlüssel. Die Sicherungsfunktion der App schließt sie aus. Eine direkte Kopie der laufenden Datenbank enthält dagegen die Schlüssel-Hashes und muss geschützt werden.
