#!/usr/bin/env python
r"""Comprueba Django/PostgreSQL por HTTP y elimina sus datos temporales.

Desde la raíz del proyecto, con DATABASE_URL configurada y migraciones aplicadas:
    .venv/bin/python scripts/smoke_neon.py
    .\.venv\Scripts\python.exe scripts/smoke_neon.py

Usa DEBUG=True y ALLOWED_HOSTS con 127.0.0.1 para el servidor local de prueba.
No modifica archivos de configuración, no aplica migraciones y no sube adjuntos.
"""

from __future__ import annotations

import argparse
from decimal import Decimal
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]
ADVANCE = Decimal("1250.75")
RECOGNIZED = Decimal("1000.25")
BALANCE = Decimal("250.50")


class SmokeFailure(Exception):
    """Fallo de una condición necesaria para demostrar la integración."""


def require(condition, message):
    if not condition:
        raise SmokeFailure(message)


def report(message):
    print(message, flush=True)


def redact(message, secret_values):
    for value in sorted((v for v in secret_values if v), key=len, reverse=True):
        message = message.replace(str(value), "[oculto]")
    return re.sub(r"postgres(?:ql)?://[^\s'\"]+", "[conexion oculta]", message)


def safe_error(error, secret_values):
    message = redact(str(error), secret_values)
    return f"{type(error).__name__}: {message.splitlines()[0][:400] if message else 'sin detalle'}"


def show_startup_log(server_log, secret_values):
    if server_log is None:
        return
    try:
        server_log.flush()
        server_log.seek(0)
        lines = [line for line in server_log.read().splitlines() if line.strip()][-8:]
        if lines:
            report("Detalle del arranque del servidor (últimas líneas, secretos ocultos):")
            for line in lines:
                report("  " + redact(line, secret_values)[:400])
    except Exception:
        report("No se pudo leer el diagnóstico local del arranque.")


class HttpSession:
    def __init__(self, base_url, csrf_cookie_name, session_cookie_name):
        self.base_url = base_url
        self.csrf_cookie_name = csrf_cookie_name
        self.session_cookie_name = session_cookie_name
        self.cookies = CookieJar()
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(self.cookies))
        self.created_session_keys = set()

    def request(self, method, path, values=None, timeout=20):
        headers = {"Referer": self.base_url + "/auth/login/"}
        data = None
        if method == "POST":
            csrf = next(
                (c.value for c in self.cookies if c.name == self.csrf_cookie_name),
                None,
            )
            require(csrf, "La página de login no entregó la cookie CSRF.")
            data = urlencode({**(values or {}), "csrfmiddlewaretoken": csrf}).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            headers["Origin"] = self.base_url
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, urlsplit(response.url).path, response.read()
        except HTTPError as error:
            status = error.code
            error.close()
            raise SmokeFailure(f"{method} {path} devolvió HTTP {status}.") from None
        finally:
            self.created_session_keys.update(
                c.value for c in self.cookies if c.name == self.session_cookie_name
            )

    def login(self, username, password):
        status, _, _ = self.request("GET", "/auth/login/")
        require(status == 200, "No se pudo abrir el formulario de login.")
        status, path, _ = self.request(
            "POST", "/auth/login/", {"username": username, "password": password}
        )
        require(
            status == 200 and path == "/applus/" and self.created_session_keys,
            "El login HTTP no abrió la aplicación con una sesión autenticada.",
        )

    def json(self, method, path, values=None, expected_status=200):
        status, returned_path, body = self.request(method, path, values)
        require(
            status == expected_status and returned_path == path,
            f"{method} {path} no devolvió la respuesta HTTP esperada.",
        )
        try:
            return json.loads(body)
        except (ValueError, UnicodeDecodeError):
            raise SmokeFailure(f"{method} {path} no devolvió JSON válido.") from None


def available_port(requested):
    if requested:
        return requested
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for_server(process, client):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        require(process.poll() is None, "El servidor Django terminó antes de estar listo.")
        try:
            status, _, _ = client.request("GET", "/auth/login/", timeout=2)
            require(status == 200, "El servidor no entregó el formulario de login.")
            return
        except (URLError, TimeoutError):
            time.sleep(0.2)
    raise SmokeFailure("El servidor Django no estuvo listo dentro de 30 segundos.")


def stop_server(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def verify_response(data, anticipo_code, legalizacion_code):
    require(data.get("codigo") == anticipo_code, "Se recuperó otro anticipo.")
    require(Decimal(str(data.get("valor"))) == ADVANCE, "El importe del anticipo cambió.")
    legalizacion = data.get("legalizacion", {})
    require(legalizacion.get("codigo") == legalizacion_code, "La legalización no coincide.")
    require(legalizacion.get("estado") == "parcial", "El resultado no quedó como parcial.")
    require(
        Decimal(str(legalizacion.get("presentado"))) == ADVANCE
        and Decimal(str(legalizacion.get("reconocido"))) == RECOGNIZED
        and Decimal(str(legalizacion.get("devuelto"))) == BALANCE,
        "Los importes de la legalización no conservaron sus decimales.",
    )
    require(ADVANCE - Decimal(str(legalizacion["reconocido"])) == BALANCE, "Saldo incorrecto.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="Puerto local; por defecto uno libre.")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port debe estar entre 0 y 65535")

    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    identifier = secrets.token_hex(8)
    username = f"neon_smoke_{identifier}"
    password = secrets.token_urlsafe(32)
    anticipo_code = f"SMOKE-A-{identifier}"
    legalizacion_code = f"SMOKE-L-{identifier}"
    secret_values = [password, os.environ.get("DATABASE_URL", "")]
    process = None
    server_log = None
    connection = None
    user_pk = None
    clients = []
    exit_code = 0
    stage = "carga de Django"

    try:
        import django

        django.setup()
        from django.conf import settings
        from django.contrib.auth import get_user_model
        from django.contrib.sessions.models import Session
        from django.db import connection as django_connection, transaction
        from django.db.migrations.executor import MigrationExecutor
        from django.http.request import validate_host
        from django.utils import timezone

        from app_applus.models import Anticipo

        connection = django_connection
        secret_values.extend([
            os.environ.get("DATABASE_URL", ""),
            os.environ.get("DATABASE_URL_UNPOOLED", ""),
            settings.SECRET_KEY,
            connection.settings_dict.get("PASSWORD", ""),
            connection.settings_dict.get("USER", ""),
        ])
        require(connection.vendor == "postgresql", "DATABASE_URL debe apuntar a PostgreSQL; no se prueba SQLite.")
        require(settings.DEBUG, "Esta prueba local requiere DEBUG=True; no se modificó tu configuración.")
        require(
            not settings.ALLOWED_HOSTS or validate_host("127.0.0.1", settings.ALLOWED_HOSTS),
            "ALLOWED_HOSTS debe permitir 127.0.0.1 para esta prueba local.",
        )

        stage = "conexión PostgreSQL y TLS"
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_setting('server_version')")
            version = cursor.fetchone()[0]
        tls = getattr(getattr(connection.connection, "pgconn", None), "ssl_in_use", False)
        require(bool(tls), "La conexión de Django a PostgreSQL no demuestra TLS activo.")
        version_number = re.match(r"\d+(?:\.\d+)*", version)
        require(version_number, "PostgreSQL no devolvió una versión reconocible.")
        report(f"OK: PostgreSQL {version_number.group()}; TLS activo en la conexión del cliente.")

        stage = "estado de migraciones"
        executor = MigrationExecutor(connection)
        require(
            not executor.migration_plan(executor.loader.graph.leaf_nodes()),
            "Hay migraciones pendientes. Ejecuta manage.py migrate antes de esta prueba.",
        )
        report("OK: Migraciones aplicadas.")

        stage = "arranque del servidor local"
        port = available_port(args.port)
        base_url = f"http://127.0.0.1:{port}"
        client = HttpSession(base_url, settings.CSRF_COOKIE_NAME, settings.SESSION_COOKIE_NAME)
        clients.append(client)
        server_log = tempfile.TemporaryFile(mode="w+t", encoding="utf-8")
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "manage.py"), "runserver", f"127.0.0.1:{port}", "--noreload"],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=server_log,
            stderr=subprocess.STDOUT,
        )
        wait_for_server(process, client)
        report(f"OK: Servidor Django iniciado en 127.0.0.1:{port}.")

        stage = "usuario temporal y login HTTP"
        User = get_user_model()
        with transaction.atomic():
            user = User.objects.create_user(username=username, password=password)
            user_pk = user.pk
        client.login(username, password)
        report("OK: Login HTTP con CSRF y sesión autenticada (200).")

        stage = "creación HTTP del anticipo"
        today = timezone.localdate().isoformat()
        created = client.json("POST", "/api/anticipos/crear/", {
            "codigo": anticipo_code, "fecha": today, "empleado": user_pk,
            "valor": str(ADVANCE), "concepto": "Comprobación temporal de Neon",
            "proyecto": "Prueba automática temporal",
        }, expected_status=201)
        require(created.get("ok"), "La API no confirmó la creación del anticipo.")
        report("OK: Anticipo creado por HTTP (201); valor=1250.75.")

        stage = "registro y actualización HTTP de la legalización"
        legalizacion = {
            "anticipo": anticipo_code, "codigo": legalizacion_code,
            "fecha_presentado": today, "valor_presentado": str(ADVANCE),
            "estado": "revision",
        }
        reviewed = client.json("POST", "/api/legalizaciones/crear/", legalizacion, expected_status=201)
        require(reviewed.get("ok"), "La API no confirmó la legalización en revisión.")
        report("OK: Legalización en revisión creada por HTTP (201).")
        updated = client.json("POST", "/api/legalizaciones/crear/", {
            **legalizacion, "estado": "parcial", "valor_reconocido": str(RECOGNIZED),
            "motivo_devolucion": "soporte", "fecha_resultado": today,
        }, expected_status=201)
        require(updated.get("ok"), "La API no confirmó el resultado parcial.")
        verify_response(updated.get("anticipo", {}), anticipo_code, legalizacion_code)
        report("OK: Legalización parcial guardada por HTTP (201); reconocido=1000.25.")

        stage = "lectura desde una nueva sesión HTTP"
        client.request("POST", "/auth/logout/")
        second_client = HttpSession(base_url, settings.CSRF_COOKIE_NAME, settings.SESSION_COOKIE_NAME)
        clients.append(second_client)
        second_client.login(username, password)
        recovered = second_client.json("GET", f"/api/anticipo/{anticipo_code}/")
        verify_response(recovered, anticipo_code, legalizacion_code)
        report("OK: Nueva sesión HTTP recupera los datos (200); saldo pendiente=250.50.")

        stage = "persistencia desde una nueva conexión PostgreSQL"
        connection.close()
        persisted = Anticipo.objects.select_related("legalizacion").get(
            codigo=anticipo_code, empleado_id=user_pk
        )
        require(
            persisted.valor == ADVANCE and persisted.valor_reconocido == RECOGNIZED
            and persisted.saldo_pendiente == BALANCE,
            "La nueva conexión PostgreSQL no recuperó los importes esperados.",
        )
        report("OK: Nueva conexión PostgreSQL confirma persistencia; saldo pendiente=250.50.")
        second_client.request("POST", "/auth/logout/")

    except KeyboardInterrupt:
        report(f"ERROR: Prueba interrumpida durante {stage}.")
        exit_code = 130
    except Exception as error:
        report(f"ERROR durante {stage}: {safe_error(error, secret_values)}")
        if stage == "arranque del servidor local":
            show_startup_log(server_log, secret_values)
        exit_code = 1
    finally:
        try:
            stop_server(process)
            if process is not None:
                report("OK: Servidor local detenido.")
        except Exception as error:
            report(f"ERROR al detener el servidor: {safe_error(error, secret_values)}")
            exit_code = 1
        if server_log is not None:
            server_log.close()
        if user_pk is not None:
            try:
                connection.close()
                with transaction.atomic():
                    Anticipo.objects.filter(codigo=anticipo_code, empleado_id=user_pk).delete()
                    User.objects.filter(pk=user_pk, username=username).delete()
                    session_keys = set().union(*(c.created_session_keys for c in clients))
                    Session.objects.filter(session_key__in=session_keys).delete()
                report("OK: Usuario, anticipo, legalización y sesiones temporales eliminados.")
            except Exception as error:
                report(f"ERROR al limpiar los datos temporales: {safe_error(error, secret_values)}")
                report(f"Limpieza pendiente: usuario técnico {username}; anticipo {anticipo_code}.")
                exit_code = 1
        if connection is not None:
            connection.close()

    if exit_code == 0:
        report("RESULTADO: Integración HTTP + PostgreSQL verificada y datos de prueba eliminados.")
    else:
        report("RESULTADO: Prueba incompleta; revisa el error anterior.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
