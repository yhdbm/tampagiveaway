# Publicar Tampa GiveAway en Railway

El proyecto ya está preparado: lee su configuración de **variables de entorno**, sirve sus archivos
estáticos con WhiteNoise, usa Gunicorn y guarda la base de datos y las fotos en un **Volume** persistente.
En tu computadora todo sigue funcionando igual que antes (`python manage.py runserver`).

## Pasos

1. **Sube el código a GitHub** (repo `yhdbm/tampagiveaway`, rama `main`).
2. En [railway.com](https://railway.com) → **New Project → Deploy from GitHub repo** → elige `yhdbm/tampagiveaway`
   (si pide permiso, autoriza la app de Railway para ese repositorio).
3. **Volume (imprescindible):** en el servicio, *Settings → Volumes → Add Volume*, punto de montaje **`/data`**.
   Sin él, la base de datos y las fotos se borran en cada despliegue.
4. **Variables** (*Variables → New Variable*):

   | Variable | Valor |
   |---|---|
   | `SECRET_KEY` | una clave larga y aleatoria. Genérala con `python -c "import secrets; print(secrets.token_urlsafe(60))"` |
   | `DATA_DIR` | `/data` |
   | `DJANGO_SUPERUSER_USERNAME` | tu usuario de administrador (p. ej. `ydiaz`) |
   | `DJANGO_SUPERUSER_PASSWORD` | una contraseña larga |
   | `DJANGO_SUPERUSER_EMAIL` | tu correo |

5. **Dominio:** *Settings → Networking → Generate Domain*. Railway crea `algo.up.railway.app` y el sitio lo
   reconoce solo (`RAILWAY_PUBLIC_DOMAIN`). Si generas el dominio después del primer despliegue, haz **Redeploy**.
6. Espera a que el despliegue termine (el arranque ejecuta `migrate`, crea las categorías y el administrador).
7. Abre el dominio. Entra a `/admin/` con el usuario del paso 4. **Después borra
   `DJANGO_SUPERUSER_PASSWORD` de las variables** (el administrador ya queda creado).
8. Prueba: publica un artículo, mira que aparezca como «En revisión» y apruébalo desde la pestaña **Admin**.
   El botón **Compartir** ya copiará la dirección pública.

## Después (opcional)

- **Dominio propio:** *Networking → Custom Domain*, crea el registro DNS que indique Railway y añade la variable
  `CUSTOM_DOMAINS=tudominio.com,www.tudominio.com`. El botón Compartir usará ese dominio.
- **HSTS:** cuando todo funcione por HTTPS, pon `HSTS_SECONDS=31536000`.
- **Postgres en lugar de SQLite:** *New → Database → PostgreSQL* y en el servicio la variable
  `DATABASE_URL=${{Postgres.DATABASE_URL}}`. Las fotos siguen en el Volume.
- **Correo:** hoy el sitio no envía correos. Railway bloquea el SMTP saliente en los planes gratis y Hobby (solo
  Pro). Con un servicio por API (Resend, SendGrid, Postmark, Mailgun) funciona en cualquier plan. Variables SMTP
  disponibles: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`.

## Qué no hacer

- No subas `db.sqlite3`, `media/` ni un `.env` real a GitHub (ya están en `.gitignore`).
- No pongas más de **una réplica** del servicio: la base SQLite y las fotos viven en un solo Volume.
- La base de tu computadora (`db.sqlite3`) **no se sube**. En su lugar va `seed_data/`, una exportación limpia que se carga una sola vez en la primera ejecución: categorías, usuarios (solo nombre), artículos y fotos. **Sin** llaves, mensajes, corazones, administradores ni artículos cancelados. Cada usuario recibe una llave nueva; mírala en la pestaña **Admin** y entrégasela (o usa «Cambiar llave»). Para regenerar la exportación: `python manage.py export_clean`.

## Variables, resumen

`SECRET_KEY` (obligatoria), `DATA_DIR`, `DJANGO_SUPERUSER_*`, `CUSTOM_DOMAINS`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, `SHARE_BASE_URL`, `DATABASE_URL`, `HSTS_SECONDS`, `DJANGO_DEBUG` (en Railway es `0`
por defecto), `EMAIL_*`. Ver `.env.example`.
