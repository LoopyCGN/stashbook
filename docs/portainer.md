# Stashbook · Portainer

[Deutsch](#deutsch) · [English](#english) · [Español](#español)

## Deutsch

### Neuinstallation

1. Lege auf dem Docker-Host den Datenordner für den Containerbenutzer mit UID und GID 10001 an.

   ```sh
   sudo install -d -o 10001 -g 10001 -m 0750 /opt/stashbook/data
   ```

2. Öffne in Portainer **Stacks → Add stack**, wähle den Namen `stashbook` und kopiere die [Vorlage für das fertige Image](../deploy/portainer.ghcr.compose.yml) in den Web-Editor.
3. Setze unter **Environment variables** den Wert `IMAGE_TAG=v1.2.1` für die feste Version. Ohne Angabe lädt die Vorlage beim erneuten Bereitstellen das aktuelle `stable`-Image. Für einen anderen Datenordner setze `STASHBOOK_DATA_DIR` auf dessen absoluten Pfad.
4. Wähle **Deploy the stack**. Prüfe den Containerstatus und öffne auf dem Server [http://127.0.0.1:8080](http://127.0.0.1:8080). Über `STASHBOOK_PORT` kannst du einen freien Host-Port wählen.

**Zugriff vom Handy oder PC** · Nutze nach Möglichkeit [HTTPS](handbuch.md#https-auf-dem-raspberry-pi) und aktiviere den App-Schutz. Für direkten Zugriff im vertrauenswürdigen Heimnetz kannst du `STASHBOOK_BIND_IP` auf die LAN-Adresse des Servers setzen. HTTP überträgt Daten im Klartext. Gib den Port nicht öffentlich frei.

### Bestehenden Stack aktualisieren

Sichere die Daten außerhalb des Servers. Behalte Stack- und Dienstnamen, Port, Umgebungsvariablen und die bestehende Zuordnung zu `/app/instance` bei. Ändere im vorhandenen Stack nur die gewünschte Image-Version und aktualisiere ihn mit erneutem Image-Download. Prüfe anschließend Version, Profile und Bestand. Ist der Bestand plötzlich leer, kontrolliere vor der ersten Buchung die Zuordnung des Datenordners. Das [Update der Home-Assistant-Integration](home-assistant.md#deutsch) erfolgt separat.

**Ohne Registry** · Lade das passende Linux-Archiv aus dem [Release](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.1), prüfe die SHA-256-Summe und importiere es mit `docker load -i DATEINAME.tar.gz`. Verwende die [lokale Vorlage](../deploy/portainer.compose.yml) mit `IMAGE_TAG=v1.2.1`. Für einen eigenen Build führe im Quellordner `docker build -t stashbook:local .` aus und verwende die lokale Vorlage mit `IMAGE_TAG=local`.

[Zurück zur Übersicht](../README.md)

## English

### New installation

1. Create a data directory on the Docker host for the container user with UID and GID 10001.

   ```sh
   sudo install -d -o 10001 -g 10001 -m 0750 /opt/stashbook/data
   ```

2. In Portainer, go to **Stacks → Add stack**, name the stack `stashbook` and paste the [prebuilt image template](../deploy/portainer.ghcr.compose.yml) into the web editor.
3. In **Environment variables**, set `IMAGE_TAG=v1.2.1` to pin this version. If omitted, the template pulls the current `stable` image on redeployment. For a different data directory, set `STASHBOOK_DATA_DIR` to its absolute path.
4. Select **Deploy the stack**. Check container health and open [http://127.0.0.1:8080](http://127.0.0.1:8080) on the server. Use `STASHBOOK_PORT` to choose another free host port.

**Phone or PC access** · Prefer HTTPS and enable the app lock. For direct access on a trusted network, set `STASHBOOK_BIND_IP` to the server's LAN address. HTTP sends data in plain text. Avoid public port forwarding.

### Update an existing stack

Back up your data off the server. Keep the stack and service names, port, environment variables and existing mount at `/app/instance`. Change only the image version in the existing stack and redeploy with a fresh pull. Check the version, profiles and stock. If the inventory looks empty, verify the mount before adding entries. Update the [Home Assistant integration](home-assistant.md#english) separately.

**Without registry access** · Download the matching Linux archive from the [release](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.1), check its SHA-256 digest and run `docker load -i FILENAME.tar.gz`. Use the [local template](../deploy/portainer.compose.yml) with `IMAGE_TAG=v1.2.1`. To build from source, run `docker build -t stashbook:local .` in the project directory and use the local template with `IMAGE_TAG=local`.

[Back to overview](../README.en.md)

## Español

### Instalación nueva

1. Crea el directorio de datos en el servidor Docker para el usuario del contenedor con UID y GID 10001.

   ```sh
   sudo install -d -o 10001 -g 10001 -m 0750 /opt/stashbook/data
   ```

2. Abre **Stacks → Add stack** en Portainer, usa el nombre `stashbook` y pega la [plantilla con la imagen preparada](../deploy/portainer.ghcr.compose.yml) en el editor web.
3. En **Environment variables** fija la versión con `IMAGE_TAG=v1.2.1`. Si lo omites, la plantilla descarga la imagen `stable` vigente en cada despliegue. Para usar otro directorio de datos, asigna su ruta absoluta a `STASHBOOK_DATA_DIR`.
4. Pulsa **Deploy the stack**. Comprueba el estado del contenedor y abre [http://127.0.0.1:8080](http://127.0.0.1:8080) en el servidor. Puedes elegir otro puerto libre con `STASHBOOK_PORT`.

**Acceso desde un móvil o PC** · Usa HTTPS siempre que sea posible y activa el bloqueo. Para el acceso directo desde una red de confianza, asigna a `STASHBOOK_BIND_IP` la dirección local del servidor. HTTP transmite los datos en texto claro. Evita abrir el puerto a Internet.

### Actualizar una pila existente

Guarda una copia de seguridad fuera del servidor. Conserva los nombres de la pila y del servicio, el puerto, las variables de entorno y el montaje de `/app/instance`. Cambia solo la versión de la imagen en la pila existente y vuelve a desplegarla descargando la imagen. Comprueba la versión, los perfiles y las existencias. Si el inventario aparece vacío, verifica el montaje antes de añadir datos. Actualiza la [integración de Home Assistant](home-assistant.md#español) por separado.

**Sin acceso al registro** · Descarga el archivo para tu plataforma Linux desde la [versión publicada](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.1), comprueba su suma SHA-256 y ejecuta `docker load -i ARCHIVO.tar.gz`. Usa la [plantilla local](../deploy/portainer.compose.yml) con `IMAGE_TAG=v1.2.1`. Para compilar desde el código fuente, ejecuta `docker build -t stashbook:local .` en la carpeta del proyecto y usa la plantilla local con `IMAGE_TAG=local`.

[Volver al resumen](../README.es.md)
