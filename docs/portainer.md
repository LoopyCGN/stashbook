# Stashbook · Portainer

[Deutsch](#deutsch) · [English](#english) · [Español](#español)

## Deutsch

1. Lade das Quellarchiv auf deinen Linux-Server mit Docker und Portainer. Entpacke es und öffne ein Terminal im Ordner mit dem Dockerfile.
2. Erstelle das lokale Image und den Datenordner. Der Container läuft mit UID und GID 10001.

```sh
sudo docker build -t stashbook:local .
sudo install -d -o 10001 -g 10001 -m 0750 /opt/stashbook/data
```

3. Wähle **Stacks → Add stack**, nenne den Stack `stashbook` und kopiere die [Compose-Vorlage](../deploy/portainer.compose.yml) in den Web-Editor.
4. Der Standard `127.0.0.1:8080` ist nur auf dem Server erreichbar. Für Zugriff im Heimnetz setze unter **Environment variables** den Wert von `STASHBOOK_BIND_IP` auf die LAN-Adresse des Servers. Mit `STASHBOOK_PORT` wählst du einen freien Port. Der Ordner `STASHBOOK_DATA_DIR` liegt standardmäßig unter `/opt/stashbook/data`.
5. Wähle **Deploy the stack** und öffne die gewählte Adresse, zum Beispiel `http://192.168.1.50:8080`. Aktiviere bei Bedarf unter **Einstellungen → Daten und Sicherheit** den App-Schutz. Beschränke den Zugriff auf vertrauenswürdige Geräte.

[Zurück zur Übersicht](../README.md)

## English

1. Extract the source archive on your Linux server with Docker and Portainer. Open a terminal in the folder containing the Dockerfile.
2. Build the image and create the data directory. The container runs with UID and GID 10001.

```sh
sudo docker build -t stashbook:local .
sudo install -d -o 10001 -g 10001 -m 0750 /opt/stashbook/data
```

3. Choose **Stacks → Add stack**, name the stack `stashbook` and paste the [Compose template](../deploy/portainer.compose.yml) into the web editor.
4. The default `127.0.0.1:8080` is only reachable on the server. For home network access set `STASHBOOK_BIND_IP` to the server’s LAN address under **Environment variables**. Choose a free port with `STASHBOOK_PORT`. The host directory `STASHBOOK_DATA_DIR` defaults to `/opt/stashbook/data`.
5. Select **Deploy the stack** and open the configured address, for example `http://192.168.1.50:8080`. Enable the optional app lock under **Settings → Data and security**. Restrict access to trusted devices.

[Back to overview](../README.en.md)

## Español

1. Descomprime el archivo del código fuente en tu servidor Linux con Docker y Portainer. Abre una terminal en la carpeta que contiene el Dockerfile.
2. Construye la imagen y crea el directorio de datos. El contenedor utiliza el UID y el GID 10001.

```sh
sudo docker build -t stashbook:local .
sudo install -d -o 10001 -g 10001 -m 0750 /opt/stashbook/data
```

3. Elige **Stacks → Add stack**, llama a la pila `stashbook` y pega la [plantilla de Compose](../deploy/portainer.compose.yml) en el editor web.
4. El valor predeterminado `127.0.0.1:8080` solo permite acceder desde el servidor. Para acceder desde tu red local, asigna la IP local del servidor a `STASHBOOK_BIND_IP` en **Environment variables**. Elige un puerto libre con `STASHBOOK_PORT`. El directorio `STASHBOOK_DATA_DIR` utiliza por defecto `/opt/stashbook/data`.
5. Pulsa **Deploy the stack** y abre la dirección configurada, por ejemplo `http://192.168.1.50:8080`. Puedes activar el bloqueo en **Ajustes → Datos y seguridad**. Limita el acceso a dispositivos de confianza.

[Volver al resumen](../README.es.md)
