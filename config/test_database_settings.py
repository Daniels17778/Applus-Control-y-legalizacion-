"""Regresiones de configuración, sin credenciales ni conexiones a bases reales."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class DatabaseSettingsTests(unittest.TestCase):
    def load_settings(self, *, variables=None, files=None, migrations=False, error=False):
        """Importa los archivos reales en otro proceso con un entorno vacío.

        La copia temporal cambia BASE_DIR para que python-dotenv lea únicamente
        los archivos de esta prueba, nunca el .env del desarrollador o de CI.
        Importar settings no inicia Django ni abre conexiones a PostgreSQL.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "fixture_config"
            package.mkdir()
            (package / "__init__.py").touch()
            for name in ("settings.py", "migration_settings.py"):
                shutil.copyfile(Path(__file__).with_name(name), package / name)
            for name, contents in (files or {}).items():
                (root / name).write_text(contents, encoding="utf-8")

            # Solo conservar variables necesarias para arrancar Python en cada SO.
            environment = {
                key: value
                for key, value in os.environ.items()
                if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"}
            }
            environment["PYTHONIOENCODING"] = "utf-8"
            environment.update(variables or {})
            module = "migration_settings" if migrations else "settings"
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    """
import importlib
import json
import sys

try:
    settings = importlib.import_module(sys.argv[1])
    app_settings = importlib.import_module("fixture_config.settings")
    database = settings.DATABASES["default"]
    keys = (
        "ENGINE", "NAME", "HOST", "OPTIONS", "CONN_MAX_AGE",
        "CONN_HEALTH_CHECKS", "DISABLE_SERVER_SIDE_CURSORS",
    )
    print(json.dumps({
        "debug": settings.DEBUG,
        "database": {key: database[key] for key in keys if key in database},
        "application_host": app_settings.DATABASES["default"].get("HOST"),
    }, default=str))
except Exception as exc:
    print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
    sys.exit(1)
""",
                    f"fixture_config.{module}",
                ],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
                check=False,
            )
            self.assertEqual(
                result.returncode,
                1 if error else 0,
                result.stdout + result.stderr,
            )
            return json.loads(result.stdout)

    def test_sin_database_url_se_conserva_sqlite(self):
        database = self.load_settings()["database"]
        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(Path(database["NAME"]).name, "db.sqlite3")

    def test_prioridad_del_proceso_env_local_y_env(self):
        cases = (
            ({".env": "DATABASE_URL=postgresql://example.invalid/from_env\n"}, {}, "from_env"),
            (
                {
                    ".env": "DATABASE_URL=postgresql://example.invalid/from_env\n",
                    ".env.local": "DATABASE_URL=postgresql://example.invalid/from_local\n",
                },
                {},
                "from_local",
            ),
            (
                {
                    ".env": "DATABASE_URL=postgresql://example.invalid/from_env\n",
                    ".env.local": "DATABASE_URL=postgresql://example.invalid/from_local\n",
                },
                {"DATABASE_URL": "postgresql://example.invalid/from_process"},
                "from_process",
            ),
        )
        for files, variables, expected in cases:
            with self.subTest(source=expected):
                result = self.load_settings(files=files, variables=variables)
                self.assertEqual(result["database"]["NAME"], expected)

    def test_postgres_exige_tls_tambien_con_debug_y_admite_pooler(self):
        result = self.load_settings(variables={
            "DEBUG": "True",
            "DATABASE_URL": "postgresql://ep-example-pooler.invalid/neondb",
        })
        database = result["database"]
        self.assertTrue(result["debug"])
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["OPTIONS"]["sslmode"], "require")
        self.assertTrue(database["DISABLE_SERVER_SIDE_CURSORS"])
        self.assertTrue(database["CONN_HEALTH_CHECKS"])
        self.assertEqual(database["CONN_MAX_AGE"], 300)

    def test_conserva_parametros_de_seguridad_y_timeout_de_la_url(self):
        result = self.load_settings(variables={
            "DATABASE_URL": (
                "postgresql://example.invalid/neondb"
                "?sslmode=verify-full&channel_binding=require&connect_timeout=25"
            ),
        })
        options = result["database"]["OPTIONS"]
        self.assertEqual(options["sslmode"], "verify-full")
        self.assertEqual(options["channel_binding"], "require")
        self.assertEqual(int(options["connect_timeout"]), 25)

    def test_asgi_puede_desactivar_conexiones_persistentes(self):
        result = self.load_settings(variables={
            "DATABASE_URL": "postgresql://example.invalid/neondb",
            "DATABASE_CONN_MAX_AGE": "0",
        })
        self.assertEqual(result["database"]["CONN_MAX_AGE"], 0)

    def test_migraciones_usan_url_directa_y_conservan_pooler_de_la_app(self):
        result = self.load_settings(migrations=True, files={
            ".env.local": (
                "DATABASE_URL=postgresql://ep-example-pooler.invalid/neondb\n"
                "DATABASE_URL_UNPOOLED=postgresql://ep-example.invalid/neondb\n"
            ),
        })
        self.assertEqual(result["database"]["HOST"], "ep-example.invalid")
        self.assertEqual(result["database"]["CONN_MAX_AGE"], 0)
        self.assertEqual(result["database"]["OPTIONS"]["sslmode"], "require")
        self.assertEqual(result["application_host"], "ep-example-pooler.invalid")

    def test_migraciones_rechazan_url_ausente_pooler_y_otro_motor(self):
        cases = (
            ({}, "Falta DATABASE_URL_UNPOOLED"),
            (
                {"DATABASE_URL_UNPOOLED": "postgresql://ep-example-pooler.invalid/neondb"},
                "host directo",
            ),
            ({"DATABASE_URL_UNPOOLED": "sqlite:///:memory:"}, "PostgreSQL"),
        )
        for variables, message in cases:
            with self.subTest(message=message):
                result = self.load_settings(
                    migrations=True, variables=variables, error=True
                )
                self.assertEqual(result["error"], "ImproperlyConfigured")
                self.assertIn(message, result["message"])
