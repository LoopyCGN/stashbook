<p align="center"><img src="static/mark.svg" width="72" alt=""></p>
<h1 align="center">Stashbook</h1>
<p align="center"><a href="README.md">Deutsch</a> · <a href="README.en.md">English</a> · <strong>Español</strong></p>

**¿Cuánto te queda, para cuántos días y cuánto te ha costado?** Stashbook gestiona tu inventario personal de cannabis en tu propio ordenador o Raspberry Pi. Accede desde el navegador del móvil o del PC. Las compras, las fotos y los registros se guardan en una base de datos SQLite local. No necesitas una cuenta en la nube.

[Instalación](#instalación) · [Funciones](#funciones) · [Manual en alemán](docs/handbuch.md) · [Hoja de ruta](TODO.md)

![Cinco variedades de ejemplo con existencias totales, días restantes, consumo medio, consumo de hoy y valor en stock](docs/screenshots/es-stock.png)

## Funciones

| Sección | Qué puedes hacer |
| --- | --- |
| Inventario | Registrar compras, lotes, ubicaciones y precios. Ajustar el peso real, activar alertas y deshacer salidas rápidas. |
| Variedades | Comparar variedades y lotes con fotos, notas, valoraciones, etiquetas y preferencias de recompra. |
| Estadísticas | Estimar los días restantes, consultar el consumo y los días sin consumo registrado, comparar meses y seguir el presupuesto. |
| Perfiles | Separar inventarios y elegir un PIN opcional por perfil. Proteger toda la aplicación con un PIN o contraseña común. |
| Datos | Programar copias con fotos, restaurar una copia, exportar CSV o JSON y revisar las compras antes de importarlas. |
| [API REST](docs/api.md) desde v1.1 | Consultar existencias, días de suministro y alertas con una clave por aplicación. Compartir nombres y cantidades por variedad de forma opcional. |
| [Home Assistant](docs/home-assistant.md#español) desde v1.2 | Consultar días de suministro y existencias totales. Activar otras cuatro entidades si se necesitan. |
| Dispositivos | Elegir español, alemán o inglés, cambiar el tema e instalar la aplicación web de forma opcional. |

| Estadísticas y presupuesto | Móvil |
| --- | --- |
| [![Tema oscuro con presupuesto mensual y gráfico de consumo](docs/screenshots/es-stats.png)](docs/screenshots/es-stats.png) | [![Inventario móvil con el consumo de hoy y la opción de descuento rápido](docs/screenshots/es-mobile.png)](docs/screenshots/es-mobile.png) |

Todas las capturas muestran datos ficticios.

## Instalación

**[Descargar Stashbook v1.2.1](https://github.com/LoopyCGN/stashbook/releases/tag/v1.2.1)** · Código fuente e imágenes Docker para Linux en AMD64 y ARM64.

[![Abrir en Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=LoopyCGN&repository=stashbook-home-assistant&category=integration)

### Docker Compose

Instala Docker con Compose v2 en un PC con Linux o una Raspberry Pi con sistema de 64 bits. Guarda el [archivo compose.yaml](https://github.com/LoopyCGN/stashbook/releases/download/v1.2.1/compose.yaml) en una carpeta vacía y abre allí una terminal. Docker descarga la imagen correspondiente para AMD64 o ARM64.

```sh
docker compose up -d
docker compose ps
```

Abre [http://localhost:8080](http://localhost:8080) en el mismo equipo. El inventario inicial está vacío. Elige **ES** en el menú de idiomas. En **Ajustes → Datos y seguridad** puedes activar el bloqueo. Pulsa **Registrar compra** para añadir tu primera variedad.

**Acceder a la Raspberry Pi desde un móvil o PC.** Crea un archivo `.env` junto a `compose.yaml`. Sustituye la dirección de ejemplo por la IP local de tu Raspberry Pi y elige un puerto libre.

```dotenv
STASHBOOK_BIND_IP=192.168.1.50
STASHBOOK_PORT=8080
```

Ejecuta de nuevo `docker compose up -d`. En este ejemplo abrirías `http://192.168.1.50:8080`. Sin protección, cualquier persona con acceso puede leer y modificar los datos. Limita el acceso a dispositivos de confianza y evita abrir puertos a Internet. HTTP transmite los datos y el PIN en texto claro.

**Datos y actualizaciones.** El volumen `stashbook_stashbook-data` se monta en `/app/instance`. Conserva el nombre del proyecto y el archivo `.env`. Antes de actualizar, descarga una copia de seguridad en otro dispositivo. Indica la versión deseada en `.env`, por ejemplo `IMAGE_TAG=v1.2.1`, y actualiza el contenedor.

```sh
docker compose pull
docker compose up -d
```

Con `IMAGE_TAG=stable`, cada descarga obtiene la última versión estable. Usa `docker compose stop` para detener el servicio y `docker compose logs --tail=80` para ver el registro. **`down -v` elimina el volumen y sus copias locales.**

**Compilar desde el código fuente.** Descomprime el código, abre la carpeta con la [configuración de compilación](compose.yaml) y ejecuta `docker compose -p stashbook up -d --build`. Si ya tienes una pila, mantén el nombre del proyecto.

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
