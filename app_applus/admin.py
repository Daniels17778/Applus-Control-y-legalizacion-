from django.contrib import admin
from .models import Perfil, Anticipo, Legalizacion, Factura, Archivo, Reclamo


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ['usuario', 'rol', 'supervisor']
    list_filter = ['rol']
    search_fields = ['usuario__username', 'usuario__first_name', 'usuario__last_name']


@admin.register(Anticipo)
class AnticipoAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'empleado', 'fecha', 'valor', 'estado']
    list_filter = ['fecha', 'creado_en']
    search_fields = ['codigo', 'concepto', 'empleado__username']
    ordering = ['-creado_en']
    date_hierarchy = 'fecha'


@admin.register(Legalizacion)
class LegalizacionAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'anticipo', 'estado', 'valor_reconocido']
    list_filter = ['estado', 'fecha_presentado']
    search_fields = ['codigo', 'anticipo__codigo']
    ordering = ['-fecha_presentado']
    date_hierarchy = 'fecha_presentado'


@admin.register(Factura)
class FacturaAdmin(admin.ModelAdmin):
    list_display = ['doc', 'legalizacion', 'valor', 'estado']
    list_filter = ['estado']
    search_fields = ['doc', 'legalizacion__codigo']
    list_select_related = ['legalizacion']


@admin.register(Archivo)
class ArchivoAdmin(admin.ModelAdmin):
    list_display = ['anticipo', 'tipo', 'subido_en']
    list_filter = ['tipo', 'subido_en']
    search_fields = ['anticipo__codigo']
    ordering = ['-subido_en']


@admin.register(Reclamo)
class ReclamoAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'legalizacion', 'factura', 'valor', 'estado', 'fecha']
    list_filter = ['estado', 'fecha']
    search_fields = ['codigo', 'factura', 'legalizacion__codigo']
    ordering = ['-fecha']