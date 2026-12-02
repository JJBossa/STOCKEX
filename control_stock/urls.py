"""
URL configuration for control_stock project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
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
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.templatetags.static import static as url_estatica
from django.views.generic import RedirectView, TemplateView
from inventario.views import login_view


class FaviconMarca(RedirectView):
    def get_redirect_url(self, *args, **kwargs):
        return url_estatica("branding/stk-brand-01/stockex-favicon.ico")


urlpatterns = [
    path("favicon.ico", FaviconMarca.as_view(), name="marca_favicon"),
    path(
        "manifest.webmanifest",
        TemplateView.as_view(
            template_name="marca/manifest.webmanifest",
            content_type="application/manifest+json",
        ),
        name="marca_manifest",
    ),
    path(
        "admin/login/",
        login_view,
        {"administracion": True},
        name="login_administracion",
    ),
    path("admin/", admin.site.urls),
    path("", include("inventario.urls")),
    # API REST - Endpoints en paralelo (no reemplazan los existentes)
    path("api/v1/", include("inventario.api_urls")),
]

# Servir archivos media en desarrollo
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
