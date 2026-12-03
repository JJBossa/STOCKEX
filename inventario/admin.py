from functools import wraps

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group, User
from django.http import HttpResponse
from django.utils.html import format_html
from .caja import ErrorCaja, transaccion_caja
from .fiados import CONSULTAR_CUENTAS, validar_limite_credito
from .utils import es_administrador
from .models import (
    Producto, Categoria, HistorialCambio, Factura, ItemFactura, Proveedor, 
    ProductoFavorito, MovimientoStock, Venta, ItemVenta, Cotizacion, 
    ItemCotizacion, NotificacionStock, Cliente, CuentaPorCobrar, PagoCliente,
    Almacen, StockAlmacen, Transferencia, ItemTransferencia, OrdenCompra,
    ItemOrdenCompra, RecepcionMercancia
)

class AdministracionDeAccesos:
    """La gestión de roles y privilegios queda reservada a superusuarios."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class AdministracionDeUsuarios(AdministracionDeAccesos, UserAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


class AdministracionDeGrupos(AdministracionDeAccesos, GroupAdmin):
    pass


admin.site.unregister(User)
admin.site.register(User, AdministracionDeUsuarios)
admin.site.unregister(Group)
admin.site.register(Group, AdministracionDeGrupos)


class HistorialFinancieroSoloLectura:
    def has_view_permission(self, request, obj=None):
        return es_administrador(request.user) and super().has_view_permission(request, obj)

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class CambiosSoloAdministrador:
    def has_add_permission(self, request):
        return es_administrador(request.user) and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return es_administrador(request.user) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return es_administrador(request.user) and super().has_delete_permission(request, obj)


@admin.register(Categoria)
class CategoriaAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('nombre', 'color_preview', 'producto_count', 'fecha_creacion')
    search_fields = ('nombre',)
    ordering = ('nombre',)
    
    def color_preview(self, obj):
        return format_html(
            '<div style="width: 30px; height: 30px; background-color: {}; border-radius: 5px;"></div>',
            obj.color
        )
    color_preview.short_description = "Color"
    
    def producto_count(self, obj):
        return obj.producto_set.count()
    producto_count.short_description = "Productos"

@admin.register(Producto)
class ProductoAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    def has_view_permission(self, request, obj=None):
        return es_administrador(request.user) and super().has_view_permission(
            request, obj
        )

    list_display = ('nombre', 'sku', 'categoria', 'precio_compra', 'precio', 'precio_promo', 'margen_display', 'stock', 'stock_bajo_indicator', 'fecha_actualizacion', 'imagen_preview')
    list_filter = ('categoria', 'activo', 'fecha_creacion', 'stock')
    search_fields = ('nombre', 'sku', 'descripcion')
    ordering = ('nombre',)
    readonly_fields = ('imagen_preview', 'fecha_creacion', 'fecha_actualizacion', 'sku', 'margen_display')
    fieldsets = (
        ('Información del Producto', {
            'fields': ('nombre', 'sku', 'descripcion', 'categoria', 'activo')
        }),
        ('Precio y Stock', {
            'fields': ('precio_compra', 'precio', 'precio_promo', 'margen_display', 'stock', 'stock_minimo')
        }),
        ('Imagen', {
            'fields': ('imagen', 'imagen_preview')
        }),
        ('Fechas', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',)
        }),
    )
    
    def imagen_preview(self, obj):
        if obj.imagen:
            return format_html(
                '<img src="{}" style="max-height: 100px; max-width: 100px; border-radius: 5px;" />',
                obj.imagen.url
            )
        return "Sin imagen"
    imagen_preview.short_description = "Vista Previa"
    
    def stock_bajo_indicator(self, obj):
        if obj.stock_bajo:
            return format_html('<span style="color: red;">⚠ Stock Bajo</span>')
        return "✓"
    stock_bajo_indicator.short_description = "Estado"
    
    def margen_display(self, obj):
        if obj.margen_ganancia is not None:
            color = 'green' if obj.margen_ganancia > 30 else 'orange' if obj.margen_ganancia > 10 else 'red'
            return format_html('<span style="color: {};"><strong>{:.1f}%</strong></span>', color, obj.margen_ganancia)
        return "-"
    margen_display.short_description = "Margen %"

@admin.register(HistorialCambio)
class HistorialCambioAdmin(admin.ModelAdmin):
    list_display = ('producto', 'tipo_cambio', 'usuario', 'fecha', 'campo_modificado')
    list_filter = ('tipo_cambio', 'fecha')
    search_fields = ('producto__nombre', 'usuario__username')
    readonly_fields = ('producto', 'usuario', 'tipo_cambio', 'campo_modificado', 'valor_anterior', 'valor_nuevo', 'fecha', 'descripcion')
    ordering = ('-fecha',)

@admin.register(Proveedor)
class ProveedorAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'rut', 'telefono', 'email', 'fecha_creacion')
    search_fields = ('nombre', 'rut', 'email')
    ordering = ('nombre',)

class ItemFacturaInline(admin.TabularInline):
    model = ItemFactura
    extra = 0
    readonly_fields = ('subtotal', 'producto_coincidencia', 'stock_actualizado')
    fields = ('producto', 'nombre_producto', 'cantidad', 'precio_unitario', 'subtotal', 'producto_coincidencia', 'stock_actualizado')

@admin.register(Factura)
class FacturaAdmin(admin.ModelAdmin):
    list_display = ('numero_factura', 'proveedor', 'fecha_emision', 'total', 'estado', 'fecha_subida')
    list_filter = ('estado', 'fecha_emision', 'fecha_subida')
    search_fields = ('numero_factura', 'proveedor__nombre')
    readonly_fields = ('texto_extraido', 'fecha_subida', 'procesado_por')
    inlines = [ItemFacturaInline]
    ordering = ('-fecha_subida',)
    fieldsets = (
        ('Información de Factura', {
            'fields': ('numero_factura', 'proveedor', 'fecha_emision', 'total', 'estado')
        }),
        ('Archivo', {
            'fields': ('archivo',)
        }),
        ('Procesamiento', {
            'fields': ('texto_extraido', 'procesado_por', 'fecha_subida'),
            'classes': ('collapse',)
        }),
        ('Notas', {
            'fields': ('notas',)
        }),
    )

@admin.register(ItemFactura)
class ItemFacturaAdmin(admin.ModelAdmin):
    list_display = ('factura', 'producto', 'nombre_producto', 'cantidad', 'precio_unitario', 'subtotal', 'stock_actualizado')
    list_filter = ('stock_actualizado', 'producto_coincidencia')
    search_fields = ('nombre_producto', 'factura__numero_factura')
    readonly_fields = ('subtotal',)

@admin.register(ProductoFavorito)
class ProductoFavoritoAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'producto', 'fecha_agregado')
    list_filter = ('fecha_agregado',)
    search_fields = ('usuario__username', 'producto__nombre')
    ordering = ('-fecha_agregado',)

@admin.register(MovimientoStock)
class MovimientoStockAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('producto', 'tipo', 'cantidad', 'motivo', 'stock_anterior', 'stock_nuevo', 'usuario', 'fecha')
    list_filter = ('tipo', 'motivo', 'fecha')
    search_fields = ('producto__nombre', 'usuario__username', 'notas')
    readonly_fields = ('stock_anterior', 'stock_nuevo', 'fecha')
    ordering = ('-fecha',)
    date_hierarchy = 'fecha'

class ItemVentaInline(HistorialFinancieroSoloLectura, admin.TabularInline):
    model = ItemVenta
    extra = 0
    readonly_fields = ('subtotal', 'stock_anterior', 'stock_despues')
    fields = ('producto', 'nombre_producto', 'cantidad', 'precio_unitario', 'subtotal', 'stock_anterior', 'stock_despues')

@admin.register(Venta)
class VentaAdmin(HistorialFinancieroSoloLectura, admin.ModelAdmin):
    list_display = ('numero_venta', 'fecha', 'usuario', 'total', 'metodo_pago', 'cancelada', 'items_count')
    list_filter = ('metodo_pago', 'cancelada', 'fecha')
    search_fields = ('numero_venta', 'usuario__username')
    readonly_fields = ('numero_venta', 'fecha', 'subtotal', 'total', 'cambio')
    inlines = [ItemVentaInline]
    ordering = ('-fecha',)
    date_hierarchy = 'fecha'
    
    def items_count(self, obj):
        return obj.items.count()
    items_count.short_description = "Items"

@admin.register(ItemVenta)
class ItemVentaAdmin(HistorialFinancieroSoloLectura, admin.ModelAdmin):
    list_display = ('venta', 'producto', 'nombre_producto', 'cantidad', 'precio_unitario', 'subtotal')
    list_filter = ('venta__fecha',)
    search_fields = ('nombre_producto', 'venta__numero_venta')
    readonly_fields = ('subtotal',)


class ItemCotizacionInline(HistorialFinancieroSoloLectura, admin.TabularInline):
    model = ItemCotizacion
    extra = 0
    readonly_fields = ('subtotal',)
    fields = ('producto', 'nombre_producto', 'cantidad', 'precio_unitario', 'subtotal')


@admin.register(Cotizacion)
class CotizacionAdmin(HistorialFinancieroSoloLectura, admin.ModelAdmin):
    list_display = (
        "numero_cotizacion",
        "cliente_nombre",
        "fecha_creacion",
        "fecha_vencimiento",
        "total",
        "estado",
        "usuario",
        "convertida_en_venta",
    )
    list_filter = ('estado', 'fecha_creacion', 'fecha_vencimiento')
    search_fields = ('numero_cotizacion', 'cliente_nombre', 'cliente_email')
    readonly_fields = ('numero_cotizacion', 'fecha_creacion', 'subtotal', 'total')
    readonly_fields += ("convertida_en_venta",)
    inlines = [ItemCotizacionInline]
    ordering = ('-fecha_creacion',)
    date_hierarchy = 'fecha_creacion'


@admin.register(ItemCotizacion)
class ItemCotizacionAdmin(HistorialFinancieroSoloLectura, admin.ModelAdmin):
    list_display = (
        "cotizacion",
        "producto",
        "nombre_producto",
        "cantidad",
        "precio_unitario",
        "subtotal",
    )
    list_filter = ('cotizacion__fecha_creacion',)
    search_fields = ('nombre_producto', 'cotizacion__numero_cotizacion')
    readonly_fields = ('subtotal',)


@admin.register(NotificacionStock)
class NotificacionStockAdmin(admin.ModelAdmin):
    list_display = ('producto', 'stock_actual', 'stock_anterior', 'fecha', 'vista', 'notificada')
    list_filter = ('vista', 'notificada', 'fecha')
    search_fields = ('producto__nombre',)
    readonly_fields = ('fecha',)
    date_hierarchy = 'fecha'
    
    def mark_as_viewed(self, request, queryset):
        queryset.update(vista=True)
    mark_as_viewed.short_description = "Marcar como vistas"
    
    actions = [mark_as_viewed]


class ClienteAdminForm(forms.ModelForm):
    def clean_limite_credito(self):
        limite = self.cleaned_data["limite_credito"]
        try:
            validar_limite_credito(self.instance, limite)
        except ErrorCaja as error:
            raise forms.ValidationError(error.datos["mensaje"]) from error
        return limite


def bloquear_cambios_cliente(vista):
    @wraps(vista)
    def protegido(self, request, *args, **kwargs):
        if request.method != "POST":
            return vista(self, request, *args, **kwargs)
        try:
            with transaccion_caja():
                return vista(self, request, *args, **kwargs)
        except ErrorCaja as error:
            return HttpResponse(
                error.datos["mensaje"],
                status=error.estado,
                headers={"Retry-After": "1"},
            )

    return protegido


@admin.register(Cliente)
class ClienteAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    form = ClienteAdminForm

    def has_view_permission(self, request, obj=None):
        return es_administrador(request.user) and super().has_view_permission(
            request, obj
        )

    def has_change_permission(self, request, obj=None):
        return (
            obj is None or obj.principal_id is None
        ) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return (
            obj is None or obj.principal_id is None
        ) and super().has_delete_permission(request, obj)

    @bloquear_cambios_cliente
    def changeform_view(self, request, *args, **kwargs):
        return super().changeform_view(request, *args, **kwargs)

    @bloquear_cambios_cliente
    def delete_view(self, request, *args, **kwargs):
        return super().delete_view(request, *args, **kwargs)

    @bloquear_cambios_cliente
    def changelist_view(self, request, *args, **kwargs):
        return super().changelist_view(request, *args, **kwargs)

    list_display = (
        "nombre",
        "rut",
        "tipo_cliente",
        "email",
        "telefono",
        "limite_credito",
        "total_compras_display",
        "saldo_pendiente_display",
        "activo",
        "fecha_registro",
    )
    list_filter = ("tipo_cliente", "activo", "fecha_registro")
    search_fields = ("nombre", "rut", "email", "telefono")
    readonly_fields = (
        "fecha_registro",
        "total_compras",
        "cantidad_ventas",
        "saldo_pendiente",
    )
    fieldsets = (
        (
            "Información del Cliente",
            {"fields": ("nombre", "rut", "tipo_cliente", "activo")},
        ),
        ("Contacto", {"fields": ("email", "telefono", "direccion", "contacto")}),
        ("Crédito", {"fields": ("limite_credito",)}),
        (
            "Estadísticas",
            {
                "fields": ("total_compras", "cantidad_ventas", "saldo_pendiente"),
                "classes": ("collapse",),
            },
        ),
        ("Notas", {"fields": ("notas",)}),
    )

    def total_compras_display(self, obj):
        return f"${obj.total_compras:,.0f}"

    total_compras_display.short_description = "Total Compras"

    def saldo_pendiente_display(self, obj):
        saldo = obj.saldo_pendiente
        if saldo > 0:
            return format_html('<span style="color: red;">{}</span>', f"${saldo:,.0f}")
        return f"${saldo:,.0f}"

    saldo_pendiente_display.short_description = "Saldo Pendiente"


class DeudaSoloLectura(HistorialFinancieroSoloLectura):
    def has_view_permission(self, request, obj=None):
        return request.user.has_perm(CONSULTAR_CUENTAS) and super().has_view_permission(
            request, obj
        )


class PagoClienteInline(DeudaSoloLectura, admin.TabularInline):
    model = PagoCliente
    extra = 0
    readonly_fields = ("fecha_registro",)
    fields = (
        "monto",
        "fecha_pago",
        "metodo_pago",
        "referencia",
        "notas",
        "usuario",
        "fecha_registro",
    )


@admin.register(CuentaPorCobrar)
class CuentaPorCobrarAdmin(DeudaSoloLectura, admin.ModelAdmin):
    list_display = (
        "numero_documento",
        "cliente",
        "monto_total",
        "monto_pagado",
        "saldo_pendiente_display",
        "fecha_vencimiento",
        "estado",
        "esta_vencida_display",
    )
    list_filter = ("estado", "fecha_emision", "fecha_vencimiento")
    search_fields = ("numero_documento", "cliente__nombre", "cliente__rut")
    readonly_fields = (
        "numero_documento",
        "fecha_creacion",
        "saldo_pendiente",
        "esta_vencida",
    )
    inlines = [PagoClienteInline]
    date_hierarchy = "fecha_emision"

    def saldo_pendiente_display(self, obj):
        saldo = obj.saldo_pendiente
        if saldo > 0:
            return format_html('<span style="color: red;">{}</span>', f"${saldo:,.0f}")
        return f"${saldo:,.0f}"

    saldo_pendiente_display.short_description = "Saldo Pendiente"

    def esta_vencida_display(self, obj):
        if obj.esta_vencida:
            return format_html('<span style="color: red;">{}</span>', "⚠️ Vencida")
        return "✓"

    esta_vencida_display.short_description = "Estado"


@admin.register(PagoCliente)
class PagoClienteAdmin(DeudaSoloLectura, admin.ModelAdmin):
    list_display = (
        "cuenta_por_cobrar",
        "monto",
        "fecha_pago",
        "metodo_pago",
        "usuario",
        "fecha_registro",
    )
    list_filter = ("metodo_pago", "fecha_pago", "fecha_registro")
    search_fields = (
        "cuenta_por_cobrar__numero_documento",
        "cuenta_por_cobrar__cliente__nombre",
    )
    readonly_fields = ("fecha_registro",)
    date_hierarchy = "fecha_pago"


@admin.register(Almacen)
class AlmacenAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('nombre', 'codigo', 'responsable', 'activo', 'fecha_creacion')
    list_filter = ('activo', 'fecha_creacion')
    search_fields = ('nombre', 'codigo', 'responsable')
    readonly_fields = ('fecha_creacion',)


@admin.register(StockAlmacen)
class StockAlmacenAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('producto', 'almacen', 'cantidad', 'stock_minimo', 'stock_bajo_indicator', 'fecha_actualizacion')
    list_filter = ('almacen', 'fecha_actualizacion')
    search_fields = ('producto__nombre', 'almacen__nombre')
    readonly_fields = ('fecha_actualizacion', 'stock_bajo')
    
    def stock_bajo_indicator(self, obj):
        if obj.stock_bajo:
            return format_html('<span style="color: red;">⚠ Stock Bajo</span>')
        return "✓"
    stock_bajo_indicator.short_description = "Estado"


class ItemTransferenciaInline(admin.TabularInline):
    model = ItemTransferencia
    extra = 0
    fields = ('producto', 'cantidad', 'cantidad_enviada', 'cantidad_recibida')


@admin.register(Transferencia)
class TransferenciaAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('numero_transferencia', 'almacen_origen', 'almacen_destino', 'fecha_solicitud', 'fecha_transferencia', 'estado', 'usuario')
    list_filter = ('estado', 'fecha_solicitud', 'almacen_origen', 'almacen_destino')
    search_fields = ('numero_transferencia', 'almacen_origen__nombre', 'almacen_destino__nombre')
    readonly_fields = ('numero_transferencia', 'fecha_solicitud')
    inlines = [ItemTransferenciaInline]
    date_hierarchy = 'fecha_solicitud'


class ItemOrdenCompraInline(admin.TabularInline):
    model = ItemOrdenCompra
    extra = 0
    readonly_fields = ('subtotal',)
    fields = ('producto', 'cantidad', 'cantidad_recibida', 'precio_unitario', 'subtotal')


@admin.register(OrdenCompra)
class OrdenCompraAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('numero_orden', 'proveedor', 'fecha_orden', 'fecha_esperada', 'total', 'estado', 'usuario', 'fecha_creacion')
    list_filter = ('estado', 'fecha_orden', 'fecha_creacion')
    search_fields = ('numero_orden', 'proveedor__nombre')
    readonly_fields = ('numero_orden', 'fecha_creacion', 'subtotal', 'total')
    inlines = [ItemOrdenCompraInline]
    date_hierarchy = 'fecha_creacion'


@admin.register(RecepcionMercancia)
class RecepcionMercanciaAdmin(CambiosSoloAdministrador, admin.ModelAdmin):
    list_display = ('orden_compra', 'almacen', 'fecha_recepcion', 'usuario')
    list_filter = ('almacen', 'fecha_recepcion')
    search_fields = ('orden_compra__numero_orden', 'almacen__nombre')
    readonly_fields = ('fecha_recepcion',)
    date_hierarchy = 'fecha_recepcion'
