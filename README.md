# Applus — Control manual de anticipos y legalizaciones

Aplicación Django para registrar anticipos, soportes y resultados de legalización.
Todos los códigos, fechas, valores y resultados se introducen manualmente.
No requiere cuentas externas ni credenciales de proveedores de correo.

## Puesta en marcha

Con Python compatible con la versión de Django de `requirements.txt`:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env) -and -not (Test-Path .env.local)) { Copy-Item .env.example .env }
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
.\venv\Scripts\python.exe manage.py runserver
```

Configura `SECRET_KEY` en `.env`. Para desarrollo local usa `DEBUG=True`.
Abre `http://127.0.0.1:8000/auth/login/`. Los usuarios y sus roles se gestionan
desde `/admin/`; las cuentas existentes mantienen sus contraseñas.

## Conectar con Neon

El proyecto usa Django 6.0.7 y el controlador Python `psycopg` que ya figura en
`requirements.txt`. Necesitas Python 3.12 o superior. Node.js 20.19 o superior se
usa para la CLI de Neon y el comando de preparación; el servidor sigue siendo
Django.

Proyecto de Neon: **Applus Control y Legalizacion** (`bold-bonus-47910389`),
organización `org-icy-feather-64195212`. La rama final es `production` y la base
de datos es `neondb`. `dev-neon-postgres` permite comprobar las migraciones y el
flujo de la aplicación antes de hacerlo en `production`.

### 1. Preparar el entorno local

Desde la carpeta que contiene `manage.py`, en PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm i -g neon@latest
neon login
```

Completa el inicio de sesión de Neon en el navegador de ese mismo equipo.
Si la instalación global falla, sustituye `neon` por `npx neon@latest`.
Puedes reutilizar tu entorno virtual existente; no es necesario crearlo otra vez.

### 2. Descargar las variables y comprobar la rama de desarrollo

`neon.ts` ya está incluido en el repositorio. Enlaza primero la rama de prueba:

```powershell
neon link -y --org-id org-icy-feather-64195212 --project-id bold-bonus-47910389 --branch dev-neon-postgres --no-config
neon deploy
```

`neon link` y `neon deploy` descargan `DATABASE_URL` y
`DATABASE_URL_UNPOOLED` en `.env` si existe, o en `.env.local` en otro caso.
Esos archivos y `.neon` están excluidos de Git.

Django carga primero las variables del proceso, después `.env.local` y finalmente
`.env`. **Mantén las URL en un solo archivo**, ya que un valor antiguo en
`.env.local` prevalece sobre uno nuevo en `.env`. Conserva también `SECRET_KEY`,
`DEBUG=True` y `ALLOWED_HOSTS=localhost,127.0.0.1` para las pruebas locales.
Usa una clave propia para `SECRET_KEY`, no el valor de ejemplo.

La aplicación usa `DATABASE_URL`, normalmente la conexión agrupada con
`-pooler` en el host. Las migraciones utilizan `DATABASE_URL_UNPOOLED` mediante
la configuración siguiente, que rechaza una URL agrupada o ausente:

```powershell
.\venv\Scripts\python.exe manage.py migrate --settings=config.migration_settings
npm run build
.\venv\Scripts\python.exe scripts/smoke_neon.py
```

`npm run build` valida el archivo `neon.ts`, ejecuta `manage.py check` y reúne los
estáticos con `collectstatic`. No modifica la base de datos ni inicia el servidor.
El comando encuentra automáticamente un entorno activo, `.venv` o `venv`; si
necesitas elegir uno, establece `APPLUS_PYTHON` con la ruta a su ejecutable.

La prueba `smoke_neon.py` exige PostgreSQL, TLS, migraciones aplicadas y
`DEBUG=True`. Inicia un servidor Django en `127.0.0.1`, crea un usuario temporal,
inicia sesión con CSRF y registra un anticipo de `1250.75`. Después registra una
legalización parcial con `1000.25` reconocidos y confirma un saldo de `250.50`
desde otra sesión HTTP y otra conexión de base de datos. Al terminar, detiene
el servidor y elimina únicamente sus registros y sesiones temporales. Si no
puede conectar o completar algún paso, termina con un error; no sustituye la
prueba por SQLite. No sube archivos ni aplica migraciones por su cuenta.

### 3. Usar production

Cuando la prueba anterior termine correctamente:

```powershell
neon checkout production
neon deploy
.\venv\Scripts\python.exe manage.py migrate --settings=config.migration_settings
.\venv\Scripts\python.exe scripts/smoke_neon.py
.\venv\Scripts\python.exe manage.py createsuperuser
.\venv\Scripts\python.exe manage.py runserver
```

Los comandos `migrate` crean el esquema; **no trasladan datos de SQLite**.
Este procedimiento comienza con una base nueva. Los usuarios se crean en la
base que indique `DATABASE_URL` en ese momento.

`neon deploy` aplica la configuración de los servicios de Neon y descarga sus
variables; el alojamiento del servidor Django se configura por separado.
En un servidor publicado usa `DEBUG=False`, tu dominio en `ALLOWED_HOSTS` y las
variables correspondientes a `production`. `DATABASE_CONN_MAX_AGE` vale `300`
para WSGI; si sirves la aplicación mediante ASGI, configúralo en `0`.

La conexión PostgreSQL solicita SSL incluso durante el desarrollo, conserva un
`sslmode=verify-full` que ya venga en la URL y comprueba la salud de conexiones
reutilizadas. Los cursores de servidor están desactivados para funcionar con
el pooler de Neon. Para un PostgreSQL local sin TLS puedes indicar
`sslmode=disable` explícitamente; la prueba de Neon seguirá exigiendo TLS.

Los PDF, imágenes y otros soportes continúan guardándose en `media/`.
PostgreSQL guarda sus referencias, no el contenido de los archivos.

Referencias: [Django y Neon](https://neon.com/docs/guides/django),
[variables de Neon](https://neon.com/docs/cli/env) y
[neon deploy](https://neon.com/docs/cli/deploy).

## Registro manual

- **Anticipo:** escribe su código original (hasta 30 caracteres), fecha,
  responsable, valor, concepto y proyecto opcional. Puedes adjuntar un soporte.
  Los códigos no se generan automáticamente y se conservan los ceros iniciales.
- **Legalización:** escribe o selecciona el código de un anticipo existente,
  introduce el código de la legalización y registra fecha, valor y resultado.
  Para actualizarla, abre la ficha y pulsa **Actualizar legalización**.
  Cada anticipo tiene una legalización; las actualizaciones conservan su código.
- **Resultados:** en revisión no hay valor reconocido; una aprobación completa
  reconoce todo lo presentado; una aprobación parcial reconoce una parte; un
  rechazo reconoce cero. Las aprobaciones parciales y rechazos requieren motivo.
  Puedes escribir la fecha del resultado; si se omite, se usa la fecha local actual.
- **Archivos:** se vinculan al anticipo y están disponibles aunque todavía no
  exista una legalización. Se admiten PDF, Excel, CSV, imágenes y archivos de
  correspondencia adjuntados manualmente, hasta 10 MB por archivo.

Los valores admiten hasta dos decimales. Se rechazan códigos repetidos (también
si solo cambia su uso de mayúsculas), importes negativos y resultados incoherentes.
El anticipo y su soporte inicial se validan antes de guardar; un fallo al guardar
el soporte revierte la creación del anticipo.

Un trabajador ve sus datos; un supervisor ve también los de sus supervisados;
un administrador ve todos. Las facturas y los reclamos mantienen su gestión en
el panel de administración.

## Almacenamiento y actualización

SQLite usa `db.sqlite3` por defecto. `DATABASE_URL` permite configurar PostgreSQL.
Los soportes se guardan en `media/`. Para hacer una copia completa conserva tanto
la base de datos como esa carpeta. En producción configura el servicio privado
de archivos y las variables de entorno correspondientes.

Las migraciones del flujo manual conservan usuarios, anticipos, legalizaciones,
facturas, reclamos y archivos; eliminan las credenciales externas y los campos de
integración que ya no se usan. Las migraciones históricas se mantienen para poder
actualizar instalaciones existentes. Si una cuenta anterior no tiene contraseña
local, un administrador debe establecerla desde `/admin/` o con:

```powershell
.\venv\Scripts\python.exe manage.py changepassword nombre_de_usuario
```

## Verificación

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.test_settings
.\venv\Scripts\python.exe manage.py test --settings=config.test_settings
node app_applus/tests_frontend.cjs
npm run build
```

La configuración de pruebas utiliza una base SQLite en memoria, desactiva la
redirección HTTPS y usa un hash rápido exclusivamente para pruebas. Estas pruebas
no demuestran acceso a Neon; para eso ejecuta también `scripts/smoke_neon.py`.
