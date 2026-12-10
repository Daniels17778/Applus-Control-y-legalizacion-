# Applus — Control manual de anticipos y legalizaciones

Aplicación Django para registrar anticipos, soportes y resultados de legalización.
Todos los códigos, fechas, valores y resultados se introducen manualmente.
No requiere cuentas externas ni credenciales de proveedores de correo.

## Puesta en marcha

Con Python compatible con la versión de Django de `requirements.txt`:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
.\venv\Scripts\python.exe manage.py runserver
```

Configura `SECRET_KEY` en `.env`. Para desarrollo local usa `DEBUG=True`.
Abre `http://127.0.0.1:8000/auth/login/`. Los usuarios y sus roles se gestionan
desde `/admin/`; las cuentas existentes mantienen sus contraseñas.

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
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe manage.py test --settings=config.test_settings
node app_applus/tests_frontend.cjs
```

La configuración de pruebas utiliza una base SQLite en memoria, desactiva la
redirección HTTPS y usa un hash rápido exclusivamente para pruebas.
