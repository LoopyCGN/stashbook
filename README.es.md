<p align="center"><img src="static/mark.svg" width="72" alt=""></p>
<h1 align="center">Stashbook</h1>
<p align="center"><a href="README.md">Deutsch</a> · <a href="README.en.md">English</a> · <strong>Español</strong></p>

**¿Cuánto te queda, para cuántos días y cuánto te ha costado?** Stashbook gestiona tu inventario personal de cannabis en tu propio ordenador o Raspberry Pi. Accede desde el navegador del móvil o del PC. Las compras, las fotos y los registros se guardan en una base de datos SQLite local. No necesitas una cuenta en la nube.

[Instalación](#instalación) · [Funciones](#funciones) · [Manual en alemán](docs/handbuch.md) · [Hoja de ruta](TODO.md)

![Inventario con cinco variedades de ejemplo, días restantes y valor de las existencias](docs/screenshots/es-stock.png)

## Funciones

| Sección | Qué puedes hacer |
| --- | --- |
| Inventario | Registrar compras, lotes, ubicaciones y precios. Ajustar el peso real, activar alertas y deshacer salidas rápidas. |
| Variedades | Comparar variedades y lotes con fotos, notas, valoraciones, etiquetas y preferencias de recompra. |
| Estadísticas | Estimar los días restantes, consultar el consumo y los días sin consumo registrado, comparar meses y seguir el presupuesto. |
| Perfiles | Separar inventarios y elegir un PIN opcional por perfil. Proteger toda la aplicación con un PIN o contraseña común. |
| Datos | Programar copias con fotos, restaurar una copia, exportar CSV o JSON y revisar las compras antes de importarlas. |
| [API REST](docs/api.md) desde v1.1 | Consultar existencias, días de suministro y alertas con una clave por aplicación. Compartir nombres y cantidades por variedad de forma opcional. |
| [Home Assistant](docs/home-assistant.md#español) desde v1.2 | Consultar existencias y días de suministro. Activar automatizaciones cuando queden pocas existencias o se agoten. |
| Dispositivos | Elegir español, alemán o inglés, cambiar el tema e instalar la aplicación web de forma opcional. |

| Estadísticas y presupuesto | Móvil |
| --- | --- |
| [![Tema oscuro con presupuesto mensual y gráfico de consumo](docs/screenshots/es-stats.png)](docs/screenshots/es-stats.png) | [![Inventario en el móvil](docs/screenshots/es-mobile.png)](docs/screenshots/es-mobile.png) |

Todas las capturas muestran datos ficticios.

## Instalación

**[Descargar Stashbook v1.2.0](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.0)** · Código fuente e imágenes Docker para Linux en AMD64 y ARM64.

### Docker Compose

Instala Docker con Compose v2 en un PC o en una Raspberry Pi con sistema de 64 bits. Selecciona **Code → Download ZIP**, descomprime el archivo y abre una terminal en la carpeta que contiene [compose.yaml](compose.yaml). La imagen se construye a partir del código fuente.

```sh
docker compose -p stashbook up -d --build
docker compose -p stashbook ps
```

Abre [http://localhost:8080](http://localhost:8080) en el mismo equipo. El inventario inicial está vacío. Elige **ES** en el menú de idiomas. En **Ajustes → Datos y seguridad** puedes activar el bloqueo. Pulsa **Registrar compra** para añadir tu primera variedad.

**Acceder a la Raspberry Pi desde un móvil o PC.** Crea un archivo `.env` junto a `compose.yaml`. Sustituye la dirección de ejemplo por la IP local de tu Raspberry Pi y elige un puerto libre.

```dotenv
STASHBOOK_BIND_IP=192.168.1.50
STASHBOOK_PORT=8080
```

Ejecuta de nuevo `docker compose -p stashbook up -d`. En este ejemplo abrirías `http://192.168.1.50:8080`. Sin protección, cualquier persona con acceso puede leer y modificar los datos. Limita el acceso a dispositivos de confianza y evita abrir puertos a Internet. HTTP transmite los datos y el PIN en texto claro.

**Actualizaciones y almacenamiento.** El volumen `stashbook_stashbook-data` se monta en `/app/instance`. Conserva el nombre del proyecto. Haz una copia de seguridad, descomprime la versión nueva, copia tu `.env` y repite el comando con `--build`. Para detener el servicio, usa `docker compose -p stashbook stop`. Consulta el registro con `docker compose -p stashbook logs --tail=80`. El comando `down -v` elimina el volumen y sus copias.

[Portainer](docs/portainer.md#español)

### Sin Docker

En Linux o WSL con Python 3.13 y `venv`, ejecuta estos comandos desde la carpeta descomprimida. La base de datos se guarda en `instance/stashbook.sqlite3`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/waitress-serve --listen=127.0.0.1:8080 --call app:create_app
```

### Aplicación web y privacidad

El navegador admite HTTP y HTTPS. Para instalar la aplicación en el iPhone o el PC, abre una dirección HTTPS con un certificado de confianza. Puedes usar un proxy inverso o un servicio opcional como Tailscale Serve. En Safari usa **Compartir → Añadir a pantalla de inicio**. En Chrome o Edge usa **Instalar aplicación**. El servidor debe seguir disponible.

Las búsquedas locales y las estadísticas se procesan en tu servidor. Solo se envía el término a CannaLib cuando eliges la búsqueda en línea. La comprobación manual de actualizaciones consulta las versiones públicas en GitHub.

### Copias e importación

En **Ajustes → Datos y seguridad** descarga una copia y guárdala en otro dispositivo. Las copias se guardan sin cifrar. Solo caducan las automáticas. Restaurar una copia del servidor sustituye todos los perfiles, incluidas las fotos y los PIN. Antes se crea otra copia. Se conservan el bloqueo de la aplicación y la programación. Si olvidas la contraseña, ejecuta `docker compose -p stashbook exec stashbook flask --app app:create_app reset-app-password`.

Para importar compras, usa la cabecera del CSV exportado o una lista JSON con las mismas claves. Se requieren `strain`, `purchased_on` (AAAA-MM-DD), `amount_mg` y `price_cents` (precio total). Utiliza UTF-8, hasta 1.000 compras y 1 MiB. Revisa las filas omitidas antes de confirmar. Para trasladar las salidas, los recuentos y las fotos utiliza una copia completa.

## Licencia

El código de Stashbook se distribuye bajo la [GNU GPL v3.0](LICENSE) (GPL-3.0-only). Los [catálogos y las fuentes](docs/credits.md) conservan sus propias licencias.
