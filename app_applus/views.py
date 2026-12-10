from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import (
    AnticipoForm,
    ArchivoForm,
    LegalizacionForm,
    usuarios_permitidos,
)
from .models import Anticipo, Archivo, Legalizacion


def _icono_archivo(tipo):
    return {
        "excel": "📊",
        "pdf": "📕",
        "correo": "📧",
    }.get(tipo, "📄")


def _serialize_reclamo(reclamo):
    return {
        "codigo": reclamo.codigo,
        "factura": reclamo.factura,
        "valor": float(reclamo.valor),
        "motivo": reclamo.codigo,
        "estado": reclamo.get_estado_display(),
    }


def _serialize_factura(factura):
    return {
        "doc": factura.doc,
        "valor": float(factura.valor),
        "estado": factura.estado,
        "motivo": factura.motivo or "",
    }


def _serialize_archivo(archivo):
    return {
        "icono": _icono_archivo(archivo.tipo),
        "nombre": archivo.archivo.name.split("/")[-1] if archivo.archivo else "",
        "tipo": archivo.get_tipo_display(),
        "url": archivo.archivo.url if archivo.archivo else "",
    }


def _serialize_legalizacion(legalizacion, archivos):
    return {
        "codigo": legalizacion.codigo,
        "fechaPresentado": str(legalizacion.fecha_presentado),
        "presentado": float(legalizacion.valor_presentado),
        "estado": legalizacion.estado,
        "fechaResultado": (
            str(legalizacion.fecha_resultado)
            if legalizacion.fecha_resultado
            else None
        ),
        "reconocido": (
            float(legalizacion.valor_reconocido)
            if legalizacion.valor_reconocido is not None
            else 0
        ),
        "devuelto": float(legalizacion.valor_devuelto),
        "motivo": legalizacion.motivo_devolucion or "",
        "facturas": [
            _serialize_factura(f) for f in legalizacion.facturas.all()
        ],
        "archivos": [_serialize_archivo(a) for a in archivos],
        "reclamos": [
            _serialize_reclamo(r) for r in legalizacion.reclamos.all()
        ],
    }


def _serialize_anticipo(anticipo):
    data = {
        "id": anticipo.pk,
        "codigo": anticipo.codigo,
        "fecha": str(anticipo.fecha),
        "responsable": str(anticipo.empleado),
        "concepto": anticipo.concepto,
        "valor": float(anticipo.valor),
        "proyecto": anticipo.proyecto,
        "archivos": [_serialize_archivo(a) for a in anticipo.archivos.all()],
    }
    legalizacion = getattr(anticipo, "legalizacion", None)
    if legalizacion:
        data["legalizacion"] = _serialize_legalizacion(
            legalizacion, anticipo.archivos.all()
        )
    return data


def _anticipos_queryset(user=None):
    qs = Anticipo.objects.select_related("empleado", "legalizacion").prefetch_related(
        "legalizacion__facturas",
        "legalizacion__reclamos",
        "archivos",
    )
    if user is not None and user.is_authenticated:
        qs = qs.filter(empleado__in=usuarios_permitidos(user))
    return qs


@login_required
def applus(request):
    return render(request, "index2.html")


@login_required
@require_GET
def api_anticipos(request):
    data = [_serialize_anticipo(a) for a in _anticipos_queryset(request.user)]
    return JsonResponse(data, safe=False)


@login_required
@require_GET
def api_anticipo(request, codigo):
    anticipo = _anticipos_queryset(request.user).filter(codigo=codigo).first()
    if anticipo is None:
        return JsonResponse({"error": "No encontrado"}, status=404)
    return JsonResponse(_serialize_anticipo(anticipo))


@login_required
@require_GET
def api_usuarios(request):
    usuarios = usuarios_permitidos(request.user).order_by("first_name", "username")
    return JsonResponse(
        [
            {
                "id": u.pk,
                "nombre": u.get_full_name() or u.username,
            }
            for u in usuarios
        ],
        safe=False,
    )


def _errores_formulario(form):
    return JsonResponse(
        {"ok": False, "errores": form.errors.get_json_data()}, status=400
    )


@login_required
@require_POST
def crear_anticipo(request):
    form = AnticipoForm(request.POST, request.FILES, user=request.user)
    if not form.is_valid():
        return _errores_formulario(form)

    soporte = form.cleaned_data.get("soporte")
    archivo = None
    try:
        with transaction.atomic():
            anticipo = form.save(commit=False)
            anticipo.creado_por = request.user
            anticipo.save()
            if soporte:
                archivo = Archivo(anticipo=anticipo, tipo=Archivo.Tipo.OTRO,
                                  archivo=soporte, subido_por=request.user)
                archivo.save()
    except Exception as error:
        if archivo and archivo.archivo and archivo.archivo._committed:
            archivo.archivo.delete(save=False)
        if isinstance(error, IntegrityError):
            return JsonResponse({"ok": False, "error": "El código del anticipo ya está registrado. Revisa los datos."}, status=400)
        raise
    anticipo = _anticipos_queryset(request.user).get(pk=anticipo.pk)
    return JsonResponse({"ok": True, "anticipo": _serialize_anticipo(anticipo)}, status=201)


@login_required
@require_POST
def crear_legalizacion(request):
    codigo_anticipo = request.POST.get("anticipo", "").strip()
    try:
        with transaction.atomic():
            anticipo = Anticipo.objects.select_for_update().filter(
                empleado__in=usuarios_permitidos(request.user), codigo=codigo_anticipo
            ).first()
            if anticipo is None:
                return JsonResponse({"ok": False, "error": "Anticipo no encontrado."}, status=404)
            instancia = getattr(anticipo, "legalizacion", None)
            if instancia and request.POST.get("codigo", "").strip() != instancia.codigo:
                return JsonResponse({"ok": False, "error": "Este anticipo ya tiene una legalización. Actualiza el registro existente sin cambiar su código."}, status=400)
            form = LegalizacionForm(request.POST, instance=instancia)
            if not form.is_valid():
                return _errores_formulario(form)
            legalizacion = form.save(commit=False)
            legalizacion.anticipo = anticipo
            if legalizacion.estado != Legalizacion.Estado.REVISION and not legalizacion.fecha_resultado:
                legalizacion.fecha_resultado = timezone.localdate()
            legalizacion.save()
    except IntegrityError:
        return JsonResponse({"ok": False, "error": "El código de legalización ya está registrado. Revisa los datos."}, status=400)
    anticipo = _anticipos_queryset(request.user).get(pk=anticipo.pk)
    return JsonResponse({"ok": True, "anticipo": _serialize_anticipo(anticipo)}, status=201)


@login_required
@require_POST
def subir_archivo(request):
    form = ArchivoForm(request.POST, request.FILES, user=request.user)
    if not form.is_valid():
        return _errores_formulario(form)

    archivo = form.save(commit=False)
    archivo.subido_por = request.user
    archivo.save()
    return JsonResponse(
        {
            "ok": True,
            "archivo": _serialize_archivo(archivo),
        },
        status=201,
    )
