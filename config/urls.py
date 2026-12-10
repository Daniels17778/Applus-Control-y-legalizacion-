"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from app_applus.views import (
    applus,
    api_anticipos,
    api_anticipo,
    api_usuarios,
    crear_anticipo,
    crear_legalizacion,
    subir_archivo,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("applus/", applus, name="applus"),
    path("api/anticipos/", api_anticipos, name="api_anticipos"),
    path("api/anticipos/crear/", crear_anticipo, name="crear_anticipo"),
    path("api/anticipo/<str:codigo>/", api_anticipo, name="api_anticipo"),
    path("api/legalizaciones/crear/", crear_legalizacion, name="crear_legalizacion"),
    path("api/archivos/crear/", subir_archivo, name="subir_archivo"),
    path("api/usuarios/", api_usuarios, name="api_usuarios"),
    path("auth/", include("authentication.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)