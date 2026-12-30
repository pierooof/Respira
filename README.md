# Respira

**Calidad del aire y polen por barrio de Valencia.** Mapa con los 19 distritos coloreados según el índice europeo de calidad del aire (EAQI), ficha detallada con polen, previsión y recomendaciones, histórico diario con gráficos y avisos por Telegram.

🌐 Demo: <https://respira.pierooof.dev>

## Capturas

_Capturas de producción (<https://respira.pierooof.dev>, 14/12/2026). La fuente solo tenía datos hasta las 00:00, por eso la web indica «Último dato disponible»; con ≈11 km de resolución la mayoría de barrios comparten valor._

| Mapa por distrito | Ficha de barrio |
|---|---|
| ![Mapa de calidad del aire de Valencia](docs/mapa.jpg) | ![Ficha de barrio: EAQI, contaminantes y polen](docs/ficha.jpg) |

| Previsión y evolución | Móvil |
|---|---|
| ![Previsión de 5 días, polen por tipo e histórico](docs/prevision.jpg) | <img src="docs/movil-mapa.jpg" alt="Mapa en móvil" width="170"> <img src="docs/movil-ficha.jpg" alt="Ficha en móvil" width="170"> |

## Stack

Python 3.12 · Flask · SQLAlchemy (PyMySQL) · MySQL 8 (utf8mb4) · Flask-Migrate · Flask-Login · Flask-WTF (CSRF) · Flask-Limiter · httpx · APScheduler · python-telegram-bot · Chart.js (autoalojado) · Bricolage Grotesque (autoalojada) · gunicorn.

## Funcionalidades

- Seed con los **19 distritos** de Valencia y sus coordenadas.
- **Mapa de Valencia** con la silueta real de los 19 distritos (SVG con los límites oficiales del Ajuntament, sin librerías de mapas), coloreado por el EAQI actual. La página entera «respira»: el color de fondo y el ritmo de la animación dependen del nivel del aire (ver `DESIGN.md`).
- **Ficha de barrio**: valores actuales, contaminante dominante (PM10, PM2.5, NO₂, O₃), polen por tipo (gramíneas, olivo, abedul, aliso, artemisa, ambrosía) con etiquetas _bajo / moderado / alto / muy alto_ y previsión de los próximos días.
- **Recomendaciones** sencillas según el nivel (p. ej. evitar el deporte al aire libre).
- **Histórico diario** guardado por un worker y gráficos de evolución por barrio. En el primer arranque el worker rellena los últimos 30 días con datos reales de Open-Meteo.
- **Usuarios**: registro/login, barrios favoritos y avisos («avísame si el polen de gramíneas será alto mañana en mi barrio») por **Telegram**; la cuenta se vincula con un código de un solo uso desde el bot.
- **Caché** de la API en base de datos y respeto de sus límites: una única petición por hora para los 19 distritos (el plan gratuito permite 600/min y 5000/h) y reintento espaciado si falla.
- **Worker** (planificador) en un proceso separado de la web. **La web nunca llama a Open-Meteo**: lee la caché que deja el worker (si lleva >3 h sin actualizarse, muestra un aviso).
- **Límites de intentos**: 10 fallos de login / 15 min y 10 registros / hora por IP; 5 códigos erróneos / 15 min por chat en el bot. Los contadores son en memoria de cada proceso (con 2 workers de gunicorn el límite real es ≈2×).
- **Cuenta**: descargar tus datos (JSON) y borrar la cuenta desde *Mi cuenta*. **Recuperar contraseña sin correo**: quien vinculó Telegram envía `/clave` al bot y recibe un enlace de un solo uso (15 min); quien no lo vinculó no puede recuperarla (no hay envío de correos).
- **CI** (GitHub Actions): `ruff`, `pytest` (SQLite y MySQL 8), `flask db upgrade` + `flask db check` y `pip-audit` informativo. Para probar contra MySQL en local: `TEST_DATABASE_URL=mysql+pymysql://respira:respira@127.0.0.1:3306/respira_test?charset=utf8mb4 pytest`.

> Límites de distritos: [Ajuntament de València](https://opendata.vlci.valencia.es/dataset/districtes-distritos), CC BY 4.0.
>
> Datos: [Open-Meteo Air Quality](https://open-meteo.com/en/docs/air-quality-api) (CAMS/Copernicus, licencia CC BY 4.0, uso no comercial). Resolución ≈ 11 km: los valores entre barrios cercanos son muy parecidos. El polen solo se publica en temporada; fuera de ella la fuente devuelve valores casi nulos. Los umbrales de polen son orientativos (`app/services/levels.py`).

## Estructura

```
app/            Flask: config, modelos, blueprints, servicios (Open-Meteo, niveles, consejos, avisos), plantillas y estáticos
worker/         Planificador APScheduler + bot de Telegram (python -m worker.main)
scripts/        build_district_map.py: genera las siluetas SVG de los distritos a partir del GeoJSON del Ajuntament
migrations/     Migraciones Alembic (Flask-Migrate)
tests/          pytest (SQLite en memoria, sin red)
```

## Ejecución en local

Requisitos: Python 3.12+ y MySQL 8 (por ejemplo con `docker compose up -d`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # y edítalo; export $(grep -v '^#' .env | xargs)  o usa tu gestor de .env
export FLASK_APP=wsgi.py
flask db upgrade                # crea las tablas
flask seed                      # distritos + usuario demo
flask run --port 8000           # web  →  http://localhost:8000
python -m worker.main           # (otra terminal) refresca datos, histórico y bot
pytest                          # tests
```

La app carga solo variables de entorno (no lee `.env` por sí misma). Con `APP_ENV=development` funciona por http; con `APP_ENV=production` fuerza https, cookies `Secure` y HSTS.

### Credenciales demo

| Correo | Contraseña |
|---|---|
| `demo@respira.app` | `demo1234` |

El usuario demo tiene dos favoritos y un aviso de ejemplo. **Para quitarla de un despliegue público:** pon `SEED_DEMO_USER=false` (si no, `flask seed` la recrea en cada arranque) y ejecuta una vez `flask --app wsgi remove-demo` (por ejemplo en la consola de Railway). El texto de la pantalla de login con las credenciales también desaparece.

## Variables de entorno

| Variable | Descripción |
|---|---|
| `APP_ENV` | `development` o `production` |
| `APP_URL` | URL pública, p. ej. `https://respira.pierooof.dev` (enlaces de los avisos y del bot) |
| `SECRET_KEY` | Clave de sesión/CSRF (obligatoria en producción) |
| `PORT` | Puerto (Railway lo inyecta); la app escucha en `0.0.0.0` |
| `TRUSTED_PROXIES` | Nº de proxies de confianza (por defecto `1`). Si existe `CF-Connecting-IP`, se usa como IP real |
| `MYSQL_URL` | `mysql://usuario:clave@host:puerto/bd`, o bien `MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`, `MYSQLPASSWORD`, `MYSQLDATABASE` |
| `TELEGRAM_TOKEN` | Token del bot (de @BotFather). **Solo en el worker**; sin él, bot y avisos quedan desactivados |
| `TELEGRAM_BOT_USERNAME` | Usuario del bot sin `@`. **En la web** (activa «Generar código» y el enlace al bot); no es secreto |
| `SEED_DEMO_USER` | `true` (por defecto) crea la cuenta demo en el seed; `false` la desactiva |
| `CACHE_TTL_SECONDS` / `REFRESH_MINUTES` / `ALERT_HOUR` | Caché (3600), refresco del worker (60) y hora de los avisos (19) |

## Despliegue en Railway (paso a paso)

Son **tres servicios** en un mismo proyecto: MySQL, `web` y `worker` (ambos desde este repositorio).

1. **Sube el repo a GitHub.**
2. En [railway.com](https://railway.com): **New Project → Deploy from GitHub repo** y elige el repositorio. Railway lee el `Procfile` y crea solo dos servicios, **`web`** y **`worker`**.
3. **Añade MySQL**: *+ New → Database → Add MySQL*.
4. **Variables del servicio `web`** (pestaña *Variables*). Referencia las de MySQL con la sintaxis `${{ ... }}` (cambia `MySQL` por el nombre real del servicio):
   - `MYSQL_URL` = `${{MySQL.MYSQL_URL}}`
   - `APP_ENV` = `production`
   - `APP_URL` = `https://respira.pierooof.dev`
   - `SECRET_KEY` = una cadena aleatoria larga (`python -c "import secrets; print(secrets.token_urlsafe(48))"`)
   - `TRUSTED_PROXIES` = `2` (Cloudflare + Railway; ver nota de proxies más abajo)
   - `TELEGRAM_TOKEN` y `TELEGRAM_BOT_USERNAME`
5. El servicio `web` usa `railway.json`: al arrancar ejecuta `flask db upgrade && flask seed` y luego gunicorn; el healthcheck es `/health`.
6. **Servicio `worker`** (ya creado por Railway): en *Settings → Config-as-code* pon la ruta **`/railway.worker.json`** (arranca `python -m worker.main`, sin healthcheck ni dominio; si no, usaría el `railway.json` del web). Dale las **mismas variables** que a `web` (*Raw Editor* → pegar). Usa **una sola réplica**.
   > Railway marca Config-as-code como obsoleto (los ficheros siguen funcionando hasta el 2026-12-01). Después, define en cada servicio, en *Settings → Deploy*, el _Start Command_ (`Procfile`) y el _Healthcheck Path_ `/health` en `web`.
7. **Genera un dominio** en `web` (*Settings → Networking → Generate Domain*) para comprobar que funciona, y después añade el dominio propio (siguiente sección).
8. Comprueba: `https://<dominio>/health` devuelve `{"status":"ok"}` y en los logs del worker aparece `refresh: caché actualizada`.

Las migraciones se aplican en el arranque del servicio `web`; el worker espera a que existan los distritos. Comando manual si lo necesitas: `flask --app wsgi db upgrade`.

### Modo serverless (más barato)

En lugar del `worker` permanente: la web y MySQL con *Serverless* activado, `TELEGRAM_TOKEN` también en la web, y el servicio `worker` con *Start Command* `python -m worker.cron` y *Cron Schedule* `0 * * * *`. El cron registra el webhook del bot, refresca los datos y, desde las 19:00, envía los avisos.

### Bot de Telegram

1. En Telegram habla con **@BotFather** → `/newbot` y copia el token a `TELEGRAM_TOKEN`; el usuario del bot a `TELEGRAM_BOT_USERNAME`.
2. El worker usa _long polling_: no hace falta webhook ni abrir puertos. **Ejecuta una sola instancia del worker.**
3. Flujo del usuario: web → *Mi cuenta* → *Generar código* → enviar `/vincular CÓDIGO` al bot. Comandos: `/start`, `/vincular`, `/estado`, `/desvincular`, `/clave`. El worker envía a las 19:00 (hora de Madrid) los avisos cuya condición se cumple **para el día siguiente**, una vez por aviso y día; si Telegram falla reintenta a las 19:15 y 19:30, espera lo que pida un 429 y desvincula al usuario que bloquea el bot (403). Para una prueba puntual de entrega (consola del worker en Railway): `flask --app wsgi simulate-alert` envía un aviso de polen simulado «para mañana» al primer usuario vinculado, sin guardar nada.

## Conectar un subdominio de Cloudflare a Railway

Para servir la app en `respira.pierooof.dev` (dominio gestionado en Cloudflare):

1. En Railway: servicio `web` → *Settings → Networking → Custom Domain* → escribe `respira.pierooof.dev`. Railway te muestra un valor **CNAME** (algo como `xxxxx.up.railway.app`) y, a veces, un registro **TXT** de verificación.
2. En Cloudflare: *pierooof.dev → DNS → Records → Add record*:
   - Tipo `CNAME`, nombre `respira`, destino = el valor que dio Railway.
   - Si Railway pide el `TXT` (p. ej. `_railway-verify.respira`), añádelo tal cual.
   - Railway también ofrece "One-click DNS Setup" con Cloudflare (pide permisos OAuth); aquí se hizo a mano.
   - Estado del proxy: **Proxied (nube naranja)** funciona; si la verificación tarda, ponlo en _DNS only_ (gris) hasta que Railway marque el dominio como verificado y vuelve a activarlo.
3. En Cloudflare → *SSL/TLS → Overview*: modo **Full** (o *Full (strict)*). No uses *Flexible* (provocaría bucles de redirección).
4. Espera a que Railway emita el certificado (unos minutos) y abre <https://respira.pierooof.dev>.
5. Variables: `APP_URL=https://respira.pierooof.dev` y `APP_ENV=production` (ya puestas en el paso 4 del despliegue).

**Proxies.** La app va detrás de Cloudflare y del proxy de Railway. `ProxyFix` respeta `X-Forwarded-Proto` (del último proxy), `X-Forwarded-For` y `X-Forwarded-Host`; `TRUSTED_PROXIES` indica cuántos saltos de `X-Forwarded-For` se consideran de confianza (por defecto 1; con Cloudflare + Railway prueba `2`). Si llega `CF-Connecting-IP`, esa es la IP del cliente. Las URLs, redirecciones y cookies usan https en producción.

## Seguridad

Contraseñas con hash (Werkzeug/scrypt), validación de entradas, consultas parametrizadas (SQLAlchemy), protección CSRF en todos los formularios, cookies `HttpOnly` + `SameSite=Lax` (+ `Secure` en producción), redirección post-login solo a rutas internas, y cabeceras `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` y HSTS (producción).

## Mejoras futuras

- Límite de intentos de login (rate limiting con Redis) y verificación de correo / recuperación de contraseña.
- Polígonos reales de distritos/barrios en el mapa (GeoJSON del Ajuntament) y los ~88 barrios, con interpolación entre celdas del modelo.
- Alertas por hora concreta, por contaminantes y con histórico de avisos enviados; avisos por correo o notificaciones push.
- Umbrales de polen calibrados con la red aerobiológica local y datos de estaciones oficiales para contrastar el modelo.
- Webhook de Telegram en lugar de polling si se escala el worker.
