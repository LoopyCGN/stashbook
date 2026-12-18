# Stashbook für Home Assistant

[Deutsch](#deutsch) · [English](#english) · [Español](#español)

## Deutsch

Die benutzerdefinierte Integration verbindet **Stashbook ab v1.2.0** mit Home Assistant. Sie wurde mit Home Assistant Core 2026.12.2 getestet. Die sechs Sensoren eines Profils teilen sich eine Statusabfrage pro Minute. Dafür muss Home Assistant die Stashbook-Adresse erreichen können.

### Installation

1. Öffne in Stashbook **Einstellungen → Daten und Sicherheit → REST-API → Home Assistant**. Lade die Integration als ZIP herunter. Die Datei enthält ausschließlich den Integrationscode, die Übersetzungen, das Manifest und die Lizenz.
2. Entpacke die ZIP-Datei in den [Konfigurationsordner von Home Assistant](https://www.home-assistant.io/docs/configuration/), in dem auch `configuration.yaml` liegt. Prüfe, dass dort `custom_components/stashbook/manifest.json` liegt. Wenn du Portainer verwendest, gehört der Ordner ins Konfigurationsvolume von **Home Assistant**. Starte Home Assistant neu.
3. Öffne in Stashbook das gewünschte Profil. Wähle **REST-API → Neuer API-Schlüssel**, gib einen Namen ein und lasse die zusätzliche Sortenfreigabe ausgeschaltet. Kopiere den einmal angezeigten Schlüssel. Ein bestehender Leseschlüssel des Profils funktioniert ebenfalls.
4. Wähle in Home Assistant **Einstellungen → Geräte & Dienste → Integration hinzufügen → Stashbook**. Gib einen Anzeigenamen, die Basisadresse und den Schlüssel ein. Beispiel für die Adresse ist `https://stashbook.example.org`. Lass `/api/v1/status` weg. Bei getrennten Containern zeigt `localhost` auf den Home-Assistant-Container. Verwende die von dort erreichbare Stashbook-Adresse.
5. Für weitere Profile wiederhole die Schritte 3 und 4 mit eigenen Schlüsseln und unterscheidbaren Anzeigenamen.

Nutze HTTPS mit einem vertrauenswürdigen Zertifikat. HTTP überträgt den Schlüssel im Klartext. Die Integration folgt keinen Weiterleitungen. Gib direkt die Zieladresse an. Home Assistant speichert den Schlüssel und kann die Messwerte im Verlauf aufzeichnen. Berücksichtige das bei gemeinsam genutzten Dashboards und Sicherungen.

### Sensoren und Warnungen

| Sensor | Bedeutung |
| --- | --- |
| Gesamtbestand | Restmenge aller Sorten in Gramm. |
| Reichweite | Ganze Tage. Ohne berechenbaren Verbrauch erscheint „Unbekannt“. |
| Sorten mit wenig Bestand | Anzahl der noch vorhandenen Sorten an oder unter der Mengenschwelle. |
| Wenig Bestand | Mindestens eine Sorte hat die Mengenschwelle erreicht oder unterschritten und ist noch vorhanden. |
| Kurze Reichweite | Die Reichweite liegt an oder unter der Tagesgrenze. |
| Bestand leer | Der Gesamtbestand beträgt 0 g. Das gilt auch bei deaktivierten Warnschwellen. |

Die Schwellen legst du in Stashbook unter **Einstellungen → Bestandswarnungen** fest. Die Integration fragt ausschließlich [den Status](api.md) ab. Sortennamen, Fotos, Preise und Notizen werden nicht übertragen. Bei einer fehlgeschlagenen Abfrage werden die Sensoren als nicht verfügbar markiert.

**Beispiel für eine Benachrichtigung.** Erstelle in Home Assistant eine Automation mit einem [Zustandsauslöser](https://www.home-assistant.io/docs/automation/trigger/#state-trigger). Wähle die Entität **Wenig Bestand** und als Wechsel `off` → `on`. Füge die Aktion [Dauerhafte Benachrichtigung erstellen](https://www.home-assistant.io/integrations/persistent_notification/) mit der Nachricht „Bitte prüfe deinen Bestand“ hinzu. Mit dem Ausgangszustand `off` löst die Rückkehr aus „nicht verfügbar“ keine Meldung aus. Für einen vollständig aufgebrauchten Vorrat verwende **Bestand leer**.

### Schlüsselwechsel und Updates

- **Schlüssel widerrufen oder ungültig** – Erstelle einen neuen Schlüssel im selben Profil und gib ihn bei der erneuten Anmeldung in Home Assistant ein. Die Sensoren behalten ihre Kennungen.
- **Neue Serveradresse** – Wähle beim Integrationseintrag die Neukonfiguration und gib die neue Adresse und einen Schlüssel ein. Ein fremdes Profil wird abgelehnt.
- **Wiederherstellung** – Sicherungen ab v1.2 enthalten die zufällige Profilkennung, aber keine API-Schlüssel. Wenn die Kennung fehlt, etwa nach dem Einspielen einer v1.1-Sicherung, richte das Profil neu ein.
- **Neue Integrationsversion** – Ersetze den Ordner `custom_components/stashbook` durch die Version aus dem neuen ZIP und starte Home Assistant neu. Das Aktualisieren des Stashbook-Containers allein ändert die Dateien in Home Assistant nicht.
- **Zugriff beenden** – Widerrufe den Schlüssel in Stashbook und entferne den Integrationseintrag in Home Assistant.

## English

Requires Stashbook v1.2.0 or later. Tested with Home Assistant Core 2026.12.2.

1. In Stashbook, open **Settings → Data and security → REST API → Home Assistant** and download the ZIP.
2. Extract it next to Home Assistant’s `configuration.yaml`. Check for `custom_components/stashbook/manifest.json` and restart Home Assistant.
3. Create a **Status only** API key for the desired Stashbook profile. Copy it when it appears.
4. In Home Assistant, go to **Settings → Devices & services → Add integration → Stashbook**. Enter a display name, the server’s base URL and the key. Use a trusted HTTPS URL reachable from Home Assistant, without the API path. Repeat for each profile.

The integration checks total stock, days of supply, the number of strains with low stock, low stock, short supply and empty stock once a minute. It never requests strain names. Home Assistant stores the key and may keep sensor history. If a key is revoked, reauthenticate with a new key for the same profile.

## Español

Requiere Stashbook v1.2.0 o posterior. Probado con Home Assistant Core 2026.12.2.

1. En Stashbook, abre **Ajustes → Datos y seguridad → API REST → Home Assistant** y descarga el ZIP.
2. Descomprímelo junto al archivo `configuration.yaml` de Home Assistant. Comprueba que exista `custom_components/stashbook/manifest.json` y reinicia Home Assistant.
3. Crea una clave de API de **Solo estado** en el perfil deseado. Cópiala cuando aparezca.
4. En Home Assistant, abre **Ajustes → Dispositivos y servicios → Añadir integración → Stashbook**. Indica un nombre, la dirección base y la clave. Usa una dirección HTTPS de confianza accesible desde Home Assistant, sin la ruta de la API. Repite el proceso para cada perfil.

La integración consulta cada minuto las existencias totales, los días de suministro, el número de variedades con pocas existencias y las alertas de pocas existencias, pocos días de suministro y existencias agotadas. No solicita nombres de variedades. Home Assistant guarda la clave y puede conservar el historial. Si se revoca una clave, vuelve a autenticarte con otra del mismo perfil.
