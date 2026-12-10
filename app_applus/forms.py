from decimal import Decimal
from pathlib import Path

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .models import Anticipo, Legalizacion, Archivo, Reclamo, Perfil

MAX_UPLOAD_SIZE = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {
    ".pdf",
    ".xls",
    ".xlsx",
    ".csv",
    ".eml",
    ".msg",
    ".png",
    ".jpg",
    ".jpeg",
}


def usuarios_permitidos(user):
    """Usuarios que el usuario autenticado puede ver y asignar."""
    User = get_user_model()
    perfil, _ = Perfil.objects.get_or_create(usuario=user)
    if user.is_superuser or perfil.rol == Perfil.Rol.ADMINISTRADOR:
        return User.objects.all()
    if perfil.rol == Perfil.Rol.SUPERVISOR:
        return User.objects.filter(
            Q(pk=user.pk) | Q(perfil__supervisor=user)
        )
    return User.objects.filter(pk=user.pk)


def anticipos_permitidos(user):
    """Anticipos visibles para el usuario autenticado."""
    return Anticipo.objects.filter(empleado__in=usuarios_permitidos(user))


def validar_archivo(archivo):
    if Path(archivo.name).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValidationError('Tipo de archivo no permitido. Usa PDF, Excel, CSV, correo o imagen.')
    if archivo.size > MAX_UPLOAD_SIZE:
        raise ValidationError('El archivo supera el límite de 10 MB.')


class CodigoManualMixin:
    def clean_codigo(self):
        codigo = self.cleaned_data['codigo'].strip()
        existentes = self._meta.model.objects.filter(codigo__iexact=codigo)
        if self.instance.pk:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise ValidationError('Este código ya está registrado. Escribe un código diferente.')
        return codigo


class AnticipoForm(CodigoManualMixin, forms.ModelForm):
    soporte = forms.FileField(required=False, validators=[validar_archivo])

    def clean_valor(self):
        valor = self.cleaned_data['valor']
        if valor <= 0:
            raise ValidationError('El valor del anticipo debe ser mayor que cero.')
        return valor

    class Meta:
        model = Anticipo
        fields = ['codigo', 'fecha', 'empleado', 'valor', 'concepto', 'proyecto']
        widgets = {
            'codigo': forms.TextInput(attrs={'placeholder': 'ANT-2026-00126'}),
            'fecha': forms.DateInput(attrs={'type': 'date'}),
            'valor': forms.NumberInput(attrs={'placeholder': '0', 'inputmode': 'numeric'}),
            'concepto': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Motivo del anticipo'}),
            'proyecto': forms.TextInput(attrs={'placeholder': 'Nombre del proyecto'}),
        }
        labels = {
            'codigo': 'Código del anticipo',
            'fecha': 'Fecha',
            'empleado': 'Responsable',
            'valor': 'Valor',
            'concepto': 'Concepto',
            'proyecto': 'Proyecto',
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if self.user and self.user.is_authenticated:
            self.fields['empleado'].queryset = usuarios_permitidos(self.user)


class LegalizacionForm(CodigoManualMixin, forms.ModelForm):
    class Meta:
        model = Legalizacion
        fields = ['codigo', 'fecha_presentado', 'valor_presentado', 'estado',
                  'valor_reconocido', 'motivo_devolucion', 'fecha_resultado']
        widgets = {
            'codigo': forms.TextInput(attrs={'placeholder': 'LEG-2026-00079'}),
            'fecha_presentado': forms.DateInput(attrs={'type': 'date'}),
            'valor_presentado': forms.NumberInput(attrs={'placeholder': '0', 'inputmode': 'numeric'}),
            'valor_reconocido': forms.NumberInput(attrs={'placeholder': '0', 'inputmode': 'numeric'}),
            'estado': forms.Select(choices=Legalizacion.Estado.choices),
            'motivo_devolucion': forms.Select(choices=Legalizacion.MotivoDevolucion.choices),
            'fecha_resultado': forms.DateInput(attrs={'type': 'date'}),
        }
        labels = {
            'codigo': 'Código de legalización',
            'fecha_presentado': 'Fecha presentado en SALT',
            'valor_presentado': 'Valor presentado',
            'estado': 'Resultado',
            'valor_reconocido': 'Valor reconocido por contabilidad',
            'motivo_devolucion': 'Motivo del valor devuelto',
            'fecha_resultado': 'Fecha del resultado',
        }


    def clean(self):
        data = super().clean()
        presentado = data.get('valor_presentado')
        reconocido = data.get('valor_reconocido')
        estado = data.get('estado')
        if presentado is not None and presentado <= 0:
            self.add_error('valor_presentado', 'El valor presentado debe ser mayor que cero.')
        if reconocido is not None and reconocido < 0:
            self.add_error('valor_reconocido', 'El valor reconocido no puede ser negativo.')
        if estado == Legalizacion.Estado.REVISION:
            data['valor_reconocido'] = None
            data['fecha_resultado'] = None
            data['motivo_devolucion'] = ''
        elif estado == Legalizacion.Estado.APROBADA:
            if reconocido is None and 'valor_reconocido' not in self.errors:
                data['valor_reconocido'] = presentado
            elif presentado is not None and reconocido != presentado:
                self.add_error('valor_reconocido', 'Una aprobación completa debe reconocer todo el valor presentado.')
            data['motivo_devolucion'] = ''
        elif estado == Legalizacion.Estado.RECHAZADA:
            if reconocido not in (None, Decimal('0')):
                self.add_error('valor_reconocido', 'Una legalización rechazada debe tener valor reconocido cero.')
            elif 'valor_reconocido' not in self.errors:
                data['valor_reconocido'] = Decimal('0')
        elif estado == Legalizacion.Estado.PARCIAL:
            if reconocido is None or presentado is None or not Decimal('0') < reconocido < presentado:
                self.add_error('valor_reconocido', 'En una aprobación parcial, el valor reconocido debe ser mayor que cero y menor que el presentado.')
        if estado in (Legalizacion.Estado.PARCIAL, Legalizacion.Estado.RECHAZADA) and not data.get('motivo_devolucion'):
            self.add_error('motivo_devolucion', 'Selecciona el motivo del valor no reconocido.')
        if estado in (Legalizacion.Estado.APROBADA, Legalizacion.Estado.PARCIAL, Legalizacion.Estado.RECHAZADA) and not data.get('fecha_resultado'):
            data['fecha_resultado'] = timezone.localdate()
        if data.get('fecha_resultado') and data.get('fecha_presentado') and data['fecha_resultado'] < data['fecha_presentado']:
            self.add_error('fecha_resultado', 'El resultado no puede ser anterior a la presentación.')
        return data


class ArchivoForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.is_authenticated:
            self.fields['anticipo'].queryset = anticipos_permitidos(user)

    class Meta:
        model = Archivo
        fields = ['anticipo', 'tipo', 'archivo']
        widgets = {
            'anticipo': forms.Select,
            'tipo': forms.Select(choices=Archivo.Tipo.choices),
            'archivo': forms.ClearableFileInput,
        }
        labels = {
            'anticipo': 'Relacionado con (código de anticipo)',
            'tipo': 'Tipo',
            'archivo': 'Archivo',
        }

    def clean_archivo(self):
        archivo = self.cleaned_data['archivo']
        validar_archivo(archivo)
        return archivo


class ReclamoForm(forms.ModelForm):
    class Meta:
        model = Reclamo
        fields = ['codigo', 'factura', 'valor', 'estado']
        widgets = {
            'codigo': forms.TextInput(attrs={'placeholder': 'REC-2026-00001'}),
            'factura': forms.TextInput(attrs={'placeholder': 'FAC-001'}),
            'valor': forms.NumberInput(attrs={'placeholder': '0', 'inputmode': 'numeric'}),
            'estado': forms.Select(choices=Reclamo.Estado.choices),
        }
        labels = {
            'codigo': 'Código de reclamo',
            'factura': 'Factura',
            'valor': 'Valor',
            'estado': 'Estado',
        }
