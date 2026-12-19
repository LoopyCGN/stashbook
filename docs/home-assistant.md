# Stashbook für Home Assistant

[Deutsch](#deutsch) · [English](#english) · [Español](#español)

## Deutsch

Die benutzerdefinierte Integration verbindet **Stashbook ab v1.2.0** mit Home Assistant. Sie wurde mit Home Assistant Core 2026.12.2 getestet. Ab Integrationsversion 1.2.1 sind bei einer neuen Einrichtung **Reichweite** und **Gesamtbestand** aktiv. Die Integration fragt den Status einmal pro Minute und Profil ab. Dafür muss Home Assistant die Stashbook-Adresse erreichen können.

### Installation über den Marketplace

Öffne ab Home Assistant 2026.12.2 den [Marketplace-Link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration). Verbinde bei Bedarf GitHub und füge das [Integrations-Repository](https://github.com/LoopyCGN/stashbook-home-assistant) hinzu. Alternativ wähle unter **Einstellungen → Marketplace** die Option zum Hinzufügen per Link und trage `LoopyCGN/stashbook-home-assistant` ein. Installiere die Integration, starte Home Assistant bei Aufforderung neu und fahre unten mit Schritt 3 fort.

**Wechsel von der ZIP** · Sichere Home Assistant und behalte den vorhandenen Stashbook-Eintrag. Installiere die Marketplace-Version und starte Home Assistant neu. Prüfe danach deine Entitäten und Automationen. Updates der Integration erhältst du jetzt über Home Assistant. Verwende dafür keine zusätzliche manuelle ZIP.

### Alternative Installation per ZIP und Einrichtung

1. Öffne in Stashbook **Einstellungen → Daten und Sicherheit → REST-API → Home Assistant**. Dort steht die Integrationsversion neben dem ZIP-Download. Der Server liefert die geprüfte Original-ZIP auch offline aus. Server und Integration können unterschiedliche Versionsnummern haben. Die neueste eigenständige ZIP findest du bei den [Integrations-Releases](https://github.com/LoopyCGN/stashbook-home-assistant/releases/latest). Wähle eine der beiden Dateien.
2. Entpacke die ZIP-Datei in den [Konfigurationsordner von Home Assistant](https://www.home-assistant.io/docs/configuration/), in dem auch `configuration.yaml` liegt. Prüfe, dass dort `custom_components/stashbook/manifest.json` liegt. Wenn du Portainer verwendest, gehört der Ordner ins Konfigurationsvolume von **Home Assistant**. Starte Home Assistant neu.
3. Öffne in Stashbook das gewünschte Profil. Wähle **REST-API → Neuer API-Schlüssel**, gib einen Namen ein und lasse die zusätzliche Sortenfreigabe ausgeschaltet. Kopiere den einmal angezeigten Schlüssel. Ein bestehender Leseschlüssel des Profils funktioniert ebenfalls.
4. Wähle in Home Assistant **Einstellungen → Geräte & Dienste → Integration hinzufügen → Stashbook**. Gib einen Anzeigenamen, die Basisadresse und den Schlüssel ein. Beispiel für die Adresse ist `https://stashbook.example.org`. Lass `/api/v1/status` weg. Bei getrennten Docker-Bridge-Netzen zeigt `localhost` auf den Home-Assistant-Container. Läuft Home Assistant im Host-Netzwerk auf demselben Gerät und ist Stashbook am lokalen Port 8080 erreichbar, verwende `http://127.0.0.1:8080`. Passe den Port an deine Installation an.
5. Für weitere Profile wiederhole die Schritte 3 und 4 mit eigenen Schlüsseln und unterscheidbaren Anzeigenamen.

Nutze HTTPS mit einem vertrauenswürdigen Zertifikat. HTTP überträgt den Schlüssel im Klartext. Die Integration folgt keinen Weiterleitungen. Gib direkt die Zieladresse an. Home Assistant speichert den Schlüssel und kann die Messwerte im Verlauf aufzeichnen. Berücksichtige das bei gemeinsam genutzten Dashboards und Sicherungen.

### Sensoren und optionale Warnungen

Die ZIP v1.2.0 aktiviert alle sechs Entitäten. Ein Update behält deine Auswahl bei. Für eine reduzierte Ansicht öffne in Home Assistant **Einstellungen → Geräte & Dienste → Entitäten**, filtere nach Stashbook und blende die vier optionalen Entitäten aus. So funktionieren direkt darauf eingerichtete Automationen weiter. Bei einer selbst erstellten Dashboard-Karte wählst du nur Reichweite und Gesamtbestand aus.

Bei einer neuen Einrichtung mit der überarbeiteten Integration sind die letzten vier Einträge der Tabelle deaktiviert. Wenn du sie brauchst, öffne das Stashbook-Gerät und aktiviere die gewünschten Entitäten unter „Deaktivierte Entitäten“.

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
- **Manuelles ZIP-Update** – Ersetze den Ordner `custom_components/stashbook` durch die Version aus dem neuen ZIP und starte Home Assistant neu. Das Aktualisieren des Stashbook-Containers allein ändert die Dateien in Home Assistant nicht.
- **Zugriff beenden** – Widerrufe den Schlüssel in Stashbook und entferne den Integrationseintrag in Home Assistant.

## English

Requires Stashbook v1.2.0 or later. Tested with Home Assistant Core 2026.12.2.

For Home Assistant 2026.12.2 or later, [open the Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration), connect GitHub if prompted and install the integration. Restart if requested. Continue with step 3. If switching from a manual installation, back up Home Assistant first, keep the existing entry and restart after installation. Use Marketplace updates from then on.

The server includes a verified offline ZIP with its own version number. Updating the server leaves your Home Assistant installation unchanged. For manual setup use the [latest standalone ZIP](https://github.com/LoopyCGN/stashbook-home-assistant/releases/latest) or the bundled version below.

1. In Stashbook, open **Settings → Data and security → REST API → Home Assistant** and download the ZIP.
2. Extract it next to Home Assistant’s `configuration.yaml`. Check for `custom_components/stashbook/manifest.json` and restart Home Assistant.
3. Create a **Status only** API key for the desired Stashbook profile. Copy it when it appears.
4. In Home Assistant, go to **Settings → Devices & services → Add integration → Stashbook**. Enter a display name, the server’s base URL and the key. Use a trusted HTTPS URL reachable from Home Assistant, without the API path. Repeat for each profile.

Starting with integration version 1.2.1, new setups show **Days of supply** and **Total stock** by default. You can enable the low-stock count and three alerts on the device page. The v1.2.0 ZIP enabled all six entities. Updates preserve your choices. The integration checks the status once a minute. It never requests strain names. Home Assistant stores the key and may keep sensor history. If a key is revoked, reauthenticate with a new key for the same profile.

## Español

Requiere Stashbook v1.2.0 o posterior. Probado con Home Assistant Core 2026.12.2.

En Home Assistant 2026.12.2 o posterior, [abre Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration), conecta GitHub si se solicita e instala la integración. Reinicia si se solicita y continúa con el paso 3. Si ya usas el ZIP, haz una copia de seguridad antes, conserva la configuración y reinicia tras la instalación. A partir de entonces, actualiza desde Marketplace.

El servidor incluye un ZIP verificado con su propio número de versión y disponible sin conexión. Al actualizar el servidor no cambia la instalación de Home Assistant. Para la instalación manual, usa el [último ZIP independiente](https://github.com/LoopyCGN/stashbook-home-assistant/releases/latest) o la versión incluida en el servidor.

1. En Stashbook, abre **Ajustes → Datos y seguridad → API REST → Home Assistant** y descarga el ZIP.
2. Descomprímelo junto al archivo `configuration.yaml` de Home Assistant. Comprueba que exista `custom_components/stashbook/manifest.json` y reinicia Home Assistant.
3. Crea una clave de API de **Solo estado** en el perfil deseado. Cópiala cuando aparezca.
4. En Home Assistant, abre **Ajustes → Dispositivos y servicios → Añadir integración → Stashbook**. Indica un nombre, la dirección base y la clave. Usa una dirección HTTPS de confianza accesible desde Home Assistant, sin la ruta de la API. Repite el proceso para cada perfil.

Desde la versión 1.2.1 de la integración, las instalaciones nuevas muestran **Días de suministro** y **Existencias totales** de forma predeterminada. Puedes activar el recuento de variedades con pocas existencias y las tres alertas en la página del dispositivo. El ZIP v1.2.0 activaba las seis entidades. Las actualizaciones conservan tu selección. La integración consulta el estado cada minuto. No solicita nombres de variedades. Home Assistant guarda la clave y puede conservar el historial. Si se revoca una clave, vuelve a autenticarte con otra del mismo perfil.
