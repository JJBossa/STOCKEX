from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.db.models import Sum
from PIL import Image
import os
import uuid
import re
import logging
from typing import Optional

from .constants import (
    STOCK_MINIMO_DEFAULT, IMAGEN_MAX_WIDTH, IMAGEN_MAX_HEIGHT,
    IMAGEN_QUALITY, NOMBRE_PRODUCTO_MAX_LENGTH
)
from .identidad_clientes import CAMPOS_IDENTIDAD, claves_identidad
from .codigos_barras import normalizar_codigo
from .rut_clientes import normalizar_rut

logger = logging.getLogger('inventario')

def upload_to_productos(instance, filename):
    """Función para organizar las imágenes por nombre de producto"""
    ext = filename.split('.')[-1]
    nombre_limpio = instance.nombre.lower().replace(' ', '_').replace('/', '_')
    nombre_limpio = ''.join(c for c in nombre_limpio if c.isalnum() or c in ('_', '-'))
    return f'productos/{nombre_limpio}.{ext}'

class Categoria(models.Model):
    nombre = models.CharField(max_length=100, unique=True, verbose_name="Nombre de la Categoría")
    descripcion = models.TextField(blank=True, null=True, verbose_name="Descripción")
    color = models.CharField(max_length=7, default='#667eea', help_text="Color en formato hexadecimal (ej: #667eea)")
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Categoría"
        verbose_name_plural = "Categorías"
        ordering = ['nombre']

    def clean(self):
        super().clean()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", self.color or ""):
            raise ValidationError(
                {"color": "Elige un color hexadecimal, por ejemplo #667eea."}
            )

    def __str__(self):
        return self.nombre

class Producto(models.Model):
    nombre = models.CharField(max_length=200, verbose_name="Nombre del Producto")
    sku = models.CharField(
        max_length=50, 
        unique=True, 
        blank=True, 
        null=True,
        verbose_name="SKU/Código de Barras",
        help_text="Código único del producto (opcional)"
    )
    codigo_barras = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
        verbose_name="Código de barras",
    )
    descripcion = models.TextField(blank=True, null=True, verbose_name="Descripción")
    categoria = models.ForeignKey(
        Categoria, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        verbose_name="Categoría"
    )
    precio_compra = models.DecimalField(
        max_digits=10,
        decimal_places=0,
        validators=[MinValueValidator(0)],
        blank=True,
        null=True,
        verbose_name="Precio de Compra",
        help_text="Precio al que se compró el producto (para calcular margen)"
    )
    precio = models.DecimalField(
        max_digits=10, 
        decimal_places=0, 
        validators=[MinValueValidator(0)],
        verbose_name="Precio de Venta"
    )
    precio_promo = models.DecimalField(
        max_digits=10,
        decimal_places=0,
        validators=[MinValueValidator(0)],
        blank=True,
        null=True,
        verbose_name="Precio Promo",
        help_text="Precio promocional (opcional)"
    )
    stock = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="Stock"
    )
    stock_minimo = models.IntegerField(
        default=STOCK_MINIMO_DEFAULT,
        validators=[MinValueValidator(0)],
        verbose_name="Stock Mínimo",
        help_text="Alerta cuando el stock esté por debajo de este valor"
    )
    imagen = models.ImageField(
        upload_to=upload_to_productos,
        blank=True,
        null=True,
        verbose_name="Imagen del Producto",
        help_text="Sube una imagen del producto (opcional)"
    )
    activo = models.BooleanField(default=True, verbose_name="Activo", help_text="Producto visible en el catálogo")
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualización")

    class Meta:
        verbose_name = "Producto"
        verbose_name_plural = "Productos"
        ordering = ['nombre']
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(codigo_barras=""),
                name="producto_codigo_barras_no_vacio",
            )
        ]
        indexes = [
            models.Index(fields=['nombre']),  # Índice para búsquedas por nombre
            models.Index(fields=['sku']),  # Índice para búsquedas por SKU
            models.Index(fields=['activo', 'stock']),  # Índice compuesto para filtros comunes
            models.Index(fields=['categoria', 'activo']),  # Índice para filtros por categoría
            models.Index(fields=['activo', '-fecha_creacion']),  # Índice para ordenamiento
        ]

    def __str__(self):
        return f"{self.nombre} - ${self.precio:,}"

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            update_fields = kwargs["update_fields"] = frozenset(update_fields)
        if (
            update_fields is None and "codigo_barras" not in self.get_deferred_fields()
        ) or (update_fields is not None and "codigo_barras" in update_fields):
            self.codigo_barras = normalizar_codigo(self.codigo_barras)
        # Guardar stock anterior para detectar cambios
        stock_anterior = None
        if self.pk and (update_fields is None or "stock" in update_fields):
            try:
                stock_anterior = Producto.objects.get(pk=self.pk).stock
            except Producto.DoesNotExist:
                pass
        
        # Generar SKU automático si no se proporciona
        if self._state.adding and not self.sku:
            # Generar SKU basado en nombre y UUID corto
            nombre_base = self.nombre[:10].upper().replace(' ', '').replace('/', '')
            self.sku = f"{nombre_base}-{str(uuid.uuid4())[:8].upper()}"
        
        # Guardar primero
        super().save(*args, **kwargs)
        
        # Optimizar imagen después de guardar
        if update_fields is None or "imagen" in update_fields:
            self.optimizar_imagen()
        
        # Verificar si el stock bajó por debajo del mínimo y crear notificación
        if stock_anterior is not None and self.stock <= self.stock_minimo and stock_anterior > self.stock_minimo:
            # Solo crear notificación si el stock acaba de bajar por debajo del mínimo
            NotificacionStock.objects.create(
                producto=self,
                stock_anterior=stock_anterior,
                stock_actual=self.stock
            )
            logger.info(f'Notificación de stock bajo creada para {self.nombre} (Stock: {self.stock})')
    
    def optimizar_imagen(self):
        """Optimiza la imagen del producto: redimensiona y comprime"""
        if self.imagen:
            try:
                from django.conf import settings
                img_path = os.path.join(settings.MEDIA_ROOT, self.imagen.name)
                
                if os.path.exists(img_path):
                    img = Image.open(img_path)
                    
                    # Convertir a RGB si es necesario (para JPEG)
                    if img.mode in ('RGBA', 'LA', 'P'):
                        rgb_img = Image.new('RGB', img.size, (255, 255, 255))
                        if img.mode == 'P':
                            img = img.convert('RGBA')
                        if img.mode in ('RGBA', 'LA'):
                            rgb_img.paste(img, mask=img.split()[-1])
                        else:
                            rgb_img.paste(img)
                        img = rgb_img
                    
                    # Redimensionar si es muy grande (usar constantes)
                    if img.width > IMAGEN_MAX_WIDTH or img.height > IMAGEN_MAX_HEIGHT:
                        img.thumbnail((IMAGEN_MAX_WIDTH, IMAGEN_MAX_HEIGHT), Image.Resampling.LANCZOS)
                    
                    # Guardar optimizada (usar constante de calidad)
                    img.save(img_path, 'JPEG', quality=IMAGEN_QUALITY, optimize=True)
            except Exception as e:
                # Si hay error en la optimización, no romper el guardado
                print(f"Error al optimizar imagen: {e}")
                pass

    @property
    def stock_bajo(self):
        """Indica si el stock está por debajo del mínimo"""
        return self.stock <= self.stock_minimo

    @property
    def valor_inventario(self):
        """Calcula el valor total del inventario de este producto"""
        return self.precio * self.stock
    
    @property
    def margen_ganancia(self):
        """Calcula el margen de ganancia en porcentaje"""
        if self.precio_compra and self.precio_compra > 0:
            return ((self.precio - self.precio_compra) / self.precio_compra) * 100
        return None
    
    @property
    def ganancia_unitaria(self):
        """Calcula la ganancia por unidad"""
        if self.precio_compra:
            return self.precio - self.precio_compra
        return None

class HistorialCambio(models.Model):
    TIPO_CAMBIO = [
        ('crear', 'Creación'),
        ('editar', 'Edición'),
        ('eliminar', 'Eliminación'),
        ('stock', 'Cambio de Stock'),
    ]
    
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='historial')
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    tipo_cambio = models.CharField(max_length=20, choices=TIPO_CAMBIO)
    campo_modificado = models.CharField(max_length=100, blank=True, null=True)
    valor_anterior = models.TextField(blank=True, null=True)
    valor_nuevo = models.TextField(blank=True, null=True)
    fecha = models.DateTimeField(auto_now_add=True)
    descripcion = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name = "Historial de Cambio"
        verbose_name_plural = "Historial de Cambios"
        ordering = ['-fecha']

    def __str__(self):
        return f"{self.tipo_cambio} - {self.producto.nombre} - {self.fecha}"

class MovimientoStock(models.Model):
    TIPO_MOVIMIENTO = [
        ('entrada', 'Entrada'),
        ('salida', 'Salida'),
        ('ajuste', 'Ajuste'),
        ('perdida', 'Pérdida'),
        ('devolucion', 'Devolución'),
    ]
    
    MOTIVO_CHOICES = [
        ('compra', 'Compra a Proveedor'),
        ('venta', 'Venta'),
        ('ajuste_inventario', 'Ajuste de Inventario'),
        ('perdida', 'Pérdida/Rotura'),
        ('devolucion_cliente', 'Devolución de Cliente'),
        ('devolucion_proveedor', 'Devolución a Proveedor'),
        ('transferencia', 'Transferencia'),
        ('otro', 'Otro'),
    ]
    
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='movimientos')
    tipo = models.CharField(max_length=20, choices=TIPO_MOVIMIENTO, verbose_name="Tipo de Movimiento")
    cantidad = models.IntegerField(validators=[MinValueValidator(1)], verbose_name="Cantidad")
    motivo = models.CharField(max_length=50, choices=MOTIVO_CHOICES, verbose_name="Motivo")
    stock_anterior = models.IntegerField(verbose_name="Stock Anterior")
    stock_nuevo = models.IntegerField(verbose_name="Stock Nuevo")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Usuario")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    factura = models.ForeignKey('Factura', on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Factura Relacionada")

    class Meta:
        verbose_name = "Movimiento de Stock"
        verbose_name_plural = "Movimientos de Stock"
        ordering = ['-fecha']

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.producto.nombre} - {self.cantidad} unidades - {self.fecha}"

def upload_to_facturas(instance, filename):
    """Función para organizar las facturas por fecha"""
    ext = filename.split('.')[-1]
    fecha_str = instance.fecha_emision.strftime('%Y-%m-%d') if instance.fecha_emision else 'sin-fecha'
    nombre_limpio = f"{fecha_str}_{str(uuid.uuid4())[:8]}.{ext}"
    return f'facturas/{nombre_limpio}'

class Proveedor(models.Model):
    nombre = models.CharField(max_length=200, verbose_name="Nombre del Proveedor")
    rut = models.CharField(max_length=20, blank=True, null=True, verbose_name="RUT")
    contacto = models.CharField(max_length=200, blank=True, null=True, verbose_name="Contacto")
    telefono = models.CharField(max_length=50, blank=True, null=True, verbose_name="Teléfono")
    email = models.EmailField(blank=True, null=True, verbose_name="Email")
    direccion = models.TextField(blank=True, null=True, verbose_name="Dirección")
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Proveedor"
        verbose_name_plural = "Proveedores"
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

class Factura(models.Model):
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('procesada', 'Procesada'),
        ('rechazada', 'Rechazada'),
    ]
    
    numero_factura = models.CharField(max_length=100, blank=True, null=True, verbose_name="Número de Factura")
    proveedor = models.ForeignKey(Proveedor, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Proveedor")
    archivo = models.FileField(upload_to=upload_to_facturas, verbose_name="Archivo de Factura")
    fecha_emision = models.DateField(blank=True, null=True, verbose_name="Fecha de Emisión")
    fecha_subida = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Subida")
    total = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Total")
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente', verbose_name="Estado")
    texto_extraido = models.TextField(blank=True, null=True, verbose_name="Texto Extraído (OCR)")
    procesado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Procesado por")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")

    class Meta:
        verbose_name = "Factura"
        verbose_name_plural = "Facturas"
        ordering = ['-fecha_subida']

    def __str__(self):
        return f"Factura {self.numero_factura or 'N/A'} - {self.fecha_emision or 'Sin fecha'}"

class ItemFactura(models.Model):
    factura = models.ForeignKey(Factura, on_delete=models.CASCADE, related_name='items', verbose_name="Factura")
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Producto")
    nombre_producto = models.CharField(max_length=200, verbose_name="Nombre del Producto (texto extraído)")
    cantidad = models.IntegerField(default=1, validators=[MinValueValidator(1)], verbose_name="Cantidad")
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=0, default=0, verbose_name="Precio Unitario")
    subtotal = models.DecimalField(max_digits=10, decimal_places=0, default=0, verbose_name="Subtotal")
    producto_coincidencia = models.BooleanField(default=False, verbose_name="Producto Coincidió Automáticamente")
    stock_actualizado = models.BooleanField(default=False, verbose_name="Stock Actualizado")

    class Meta:
        verbose_name = "Item de Factura"
        verbose_name_plural = "Items de Factura"
        ordering = ['id']

    def __str__(self):
        return f"{self.nombre_producto} - {self.cantidad} x ${self.precio_unitario}"

    def save(self, *args, **kwargs):
        # Calcular subtotal automáticamente
        self.subtotal = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)

class ProductoFavorito(models.Model):
    """Modelo para productos favoritos de usuarios"""
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='productos_favoritos')
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='usuarios_favoritos')
    fecha_agregado = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Agregado")

    class Meta:
        verbose_name = "Producto Favorito"
        verbose_name_plural = "Productos Favoritos"
        unique_together = ['usuario', 'producto']  # Un usuario solo puede tener un producto como favorito una vez
        ordering = ['-fecha_agregado']

    def __str__(self):
        return f"{self.usuario.username} - {self.producto.nombre}"

class Venta(models.Model):
    """Modelo para registrar ventas del punto de venta"""

    class Modalidad(models.TextChoices):
        RAPIDA = "rapida", "Rápida"
        DETALLADA = "detallada", "Detallada"

    METODO_PAGO_CHOICES = [
        ('efectivo', 'Efectivo'),
        ('tarjeta', 'Tarjeta'),
        ('transferencia', 'Transferencia'),
        ('credito', 'Crédito'),
        ('mixto', 'Mixto'),
    ]

    numero_venta = models.CharField(
        max_length=50, unique=True, verbose_name="Número de Venta"
    )
    modalidad = models.CharField(
        max_length=10, choices=Modalidad.choices, null=True, blank=True
    )
    sesion_caja = models.ForeignKey(
        "SesionCaja",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ventas",
    )
    cliente = models.ForeignKey(
        "Cliente",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ventas",
        verbose_name="Cliente",
    )
    usuario = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, verbose_name="Vendedor"
    )
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Venta")
    subtotal = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Subtotal")
    descuento = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Descuento")
    total = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Total")
    metodo_pago = models.CharField(max_length=20, choices=METODO_PAGO_CHOICES, default='efectivo', verbose_name="Método de Pago")
    monto_recibido = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Monto Recibido")
    cambio = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Cambio")
    es_credito = models.BooleanField(default=False, verbose_name="Venta a Crédito", help_text="Si es crédito, se creará una cuenta por cobrar")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    cancelada = models.BooleanField(default=False, verbose_name="Venta Cancelada")

    class Meta:
        verbose_name = "Venta"
        verbose_name_plural = "Ventas"
        ordering = ['-fecha']
        permissions = (
            ("registrar_venta", "Puede registrar ventas de punto de venta"),
            ("anular_venta", "Puede anular ventas de punto de venta"),
            ("registrar_venta_fiada", "Puede registrar ventas fiadas"),
            ("consultar_estadisticas", "Puede consultar estadísticas administrativas"),
        )
        indexes = [
            models.Index(fields=["-fecha", "-id"], name="venta_fecha_id_desc_idx")
        ]

    def __str__(self):
        return f"Venta #{self.numero_venta} - ${self.total:,.0f} - {self.fecha.strftime('%d/%m/%Y %H:%M')}"
    
    def save(self, *args, **kwargs):
        if not self.numero_venta:
            self.numero_venta = f"V-{uuid.uuid4().hex}"
        super().save(*args, **kwargs)


class ItemVenta(models.Model):
    """Items de una venta"""

    venta = models.ForeignKey(
        Venta, on_delete=models.CASCADE, related_name="items", verbose_name="Venta"
    )
    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, null=True, verbose_name="Producto"
    )
    nombre_producto = models.CharField(
        max_length=200, verbose_name="Nombre del Producto"
    )
    cantidad = models.IntegerField(
        default=1, validators=[MinValueValidator(1)], verbose_name="Cantidad"
    )
    precio_unitario = models.DecimalField(
        max_digits=10, decimal_places=0, default=0, verbose_name="Precio Unitario"
    )
    subtotal = models.DecimalField(
        max_digits=10, decimal_places=0, default=0, verbose_name="Subtotal"
    )
    costo_unitario_historico = models.DecimalField(
        max_digits=10,
        decimal_places=0,
        null=True,
        editable=False,
        validators=[MinValueValidator(0)],
    )
    # NULL indica que no hubo captura. Vacío indica un producto sin categoría.
    categoria_historica_nombre = models.CharField(
        max_length=100, null=True, editable=False
    )
    categoria_historica_id = models.PositiveBigIntegerField(null=True, editable=False)
    stock_anterior = models.IntegerField(
        null=True, blank=True, verbose_name="Stock Anterior"
    )
    stock_despues = models.IntegerField(
        null=True, blank=True, verbose_name="Stock Después"
    )

    class Meta:
        verbose_name = "Item de Venta"
        verbose_name_plural = "Items de Venta"
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(costo_unitario_historico__isnull=True)
                | models.Q(costo_unitario_historico__gte=0),
                name="item_venta_costo_historico_no_negativo",
            )
        ]

    def __str__(self):
        return f"{self.nombre_producto} - {self.cantidad} x ${self.precio_unitario}"

    def save(self, *args, **kwargs):
        # Calcular subtotal automáticamente
        self.subtotal = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)


class RegistroVenta(models.Model):
    """Reserva transaccional de una clave de idempotencia por vendedor."""

    usuario = models.ForeignKey(User, on_delete=models.PROTECT)
    clave = models.UUIDField()
    huella = models.CharField(max_length=64)
    venta = models.OneToOneField(Venta, on_delete=models.CASCADE, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "clave"], name="venta_clave_unica_por_usuario"
            )
        ]


class Cotizacion(models.Model):
    """Modelo para cotizaciones a clientes"""
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('aprobada', 'Aprobada'),
        ('rechazada', 'Rechazada'),
        ('vencida', 'Vencida'),
    ]

    numero_cotizacion = models.CharField(max_length=50, unique=True, verbose_name="Número de Cotización")
    cliente = models.ForeignKey('Cliente', on_delete=models.SET_NULL, null=True, blank=True, related_name='cotizaciones', verbose_name="Cliente")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Vendedor")
    # Mantener campos legacy para compatibilidad
    cliente_nombre = models.CharField(max_length=200, blank=True, null=True, verbose_name="Nombre del Cliente (Legacy)")
    cliente_contacto = models.CharField(max_length=200, blank=True, null=True, verbose_name="Contacto")
    cliente_telefono = models.CharField(max_length=50, blank=True, null=True, verbose_name="Teléfono")
    cliente_email = models.EmailField(blank=True, null=True, verbose_name="Email")
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    fecha_vencimiento = models.DateField(verbose_name="Fecha de Vencimiento")
    subtotal = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Subtotal")
    descuento = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Descuento")
    total = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Total")
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente', verbose_name="Estado")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    convertida_en_venta = models.ForeignKey('Venta', on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Convertida en Venta")

    clave_solicitud = models.UUIDField(null=True, editable=False)
    huella_solicitud = models.CharField(max_length=64, blank=True, editable=False)

    class Meta:
        permissions = (
            (
                "aplicar_descuento_cotizacion",
                "Puede aplicar descuentos en cotizaciones",
            ),
        )
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "clave_solicitud"],
                name="cotizacion_clave_unica_por_usuario",
            )
        ]
        verbose_name = "Cotización"
        verbose_name_plural = "Cotizaciones"
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f"Cotización #{self.numero_cotizacion} - {self.cliente_nombre} - ${self.total:,.0f}"

    def save(self, *args, **kwargs):
        if not self.numero_cotizacion:
            self.numero_cotizacion = f"COT-{uuid.uuid4().hex}"
        super().save(*args, **kwargs)

    @property
    def esta_vencida(self):
        from django.utils import timezone

        return self.estado == "vencida" or (
            self.estado in ("pendiente", "aprobada")
            and timezone.localdate() > self.fecha_vencimiento
        )

    @property
    def estado_visible(self):
        return "Vencida" if self.esta_vencida else self.get_estado_display()


class ItemCotizacion(models.Model):
    """Items de una cotización"""
    cotizacion = models.ForeignKey(Cotizacion, on_delete=models.CASCADE, related_name='items', verbose_name="Cotización")
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True, verbose_name="Producto")
    nombre_producto = models.CharField(max_length=200, verbose_name="Nombre del Producto")
    cantidad = models.IntegerField(default=1, validators=[MinValueValidator(1)], verbose_name="Cantidad")
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=0, default=0, verbose_name="Precio Unitario")
    subtotal = models.DecimalField(max_digits=10, decimal_places=0, default=0, verbose_name="Subtotal")

    class Meta:
        verbose_name = "Item de Cotización"
        verbose_name_plural = "Items de Cotización"
        ordering = ['id']

    def __str__(self):
        return f"{self.nombre_producto} - {self.cantidad} x ${self.precio_unitario}"

    def save(self, *args, **kwargs):
        self.subtotal = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)


class NotificacionStock(models.Model):
    """Modelo para notificaciones de stock bajo"""
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='notificaciones_stock', verbose_name="Producto")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    vista = models.BooleanField(default=False, verbose_name="Vista")
    notificada = models.BooleanField(default=False, verbose_name="Notificada")
    stock_anterior = models.IntegerField(verbose_name="Stock Anterior")
    stock_actual = models.IntegerField(verbose_name="Stock Actual")
    
    class Meta:
        verbose_name = "Notificación de Stock"
        verbose_name_plural = "Notificaciones de Stock"
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['-fecha', 'vista']),
        ]
    
    def __str__(self):
        return f"Stock bajo: {self.producto.nombre} - {self.stock_actual} unidades"


class ClientesQuerySet(models.QuerySet):
    def bulk_create(self, objs, *args, **kwargs):
        objs = list(objs)
        for cliente in objs:
            cliente.actualizar_identidad()
        return super().bulk_create(objs, *args, **kwargs)

    def bulk_update(self, objs, fields, *args, **kwargs):
        objs = list(objs)
        claves = [
            clave for campo in fields for clave in CAMPOS_IDENTIDAD.get(campo, ())
        ]
        if claves:
            for cliente in objs:
                cliente.actualizar_identidad()
        return super().bulk_update(objs, [*fields, *claves], *args, **kwargs)


class Cliente(models.Model):
    """Modelo para gestionar clientes"""
    TIPO_CLIENTE_CHOICES = [
        ('natural', 'Persona Natural'),
        ('empresa', 'Empresa'),
    ]

    nombre = models.CharField(max_length=200, verbose_name="Nombre o Razón Social")
    rut = models.CharField(max_length=20, unique=True, blank=True, null=True, verbose_name="RUT", help_text="RUT del cliente (opcional)")
    tipo_cliente = models.CharField(max_length=20, choices=TIPO_CLIENTE_CHOICES, default='natural', verbose_name="Tipo de Cliente")
    email = models.EmailField(blank=True, null=True, verbose_name="Email")
    telefono = models.CharField(max_length=50, blank=True, null=True, verbose_name="Teléfono")
    direccion = models.TextField(blank=True, null=True, verbose_name="Dirección")
    contacto = models.CharField(max_length=200, blank=True, null=True, verbose_name="Persona de Contacto")
    limite_credito = models.DecimalField(
        max_digits=12, 
        decimal_places=0, 
        default=0, 
        validators=[MinValueValidator(0)],
        verbose_name="Límite de Crédito",
        help_text="Monto máximo de crédito permitido (0 = sin límite)"
    )
    activo = models.BooleanField(default=True, verbose_name="Activo", help_text="Cliente activo en el sistema")
    fecha_registro = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Registro")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")

    clave_alta = models.UUIDField(null=True, unique=True, editable=False)
    archivado_fiados = models.BooleanField(default=False, editable=False)
    huella_alta = models.CharField(max_length=64, blank=True, editable=False)
    nombre_busqueda = models.CharField(max_length=600, db_index=True, editable=False)
    bloque_nombre = models.CharField(max_length=2, db_index=True, editable=False)
    rut_busqueda = models.CharField(max_length=10, db_index=True, editable=False)
    telefono_busqueda = models.CharField(max_length=50, db_index=True, editable=False)
    principal = models.ForeignKey(
        "self",
        null=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="fichas_vinculadas",
    )

    objects = ClientesQuerySet.as_manager()

    class Meta:
        verbose_name = "Cliente"
        verbose_name_plural = "Clientes"
        permissions = (("crear_cliente_pos", "Puede dar de alta clientes desde POS"),)
        ordering = ['nombre']
        indexes = [
            models.Index(fields=['nombre']),
            models.Index(fields=['rut']),
            models.Index(fields=['activo']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(principal__isnull=True)
                | (models.Q(activo=False) & ~models.Q(pk=models.F("principal"))),
                name="cliente_vinculado_inactivo_y_distinto",
            ),
        ]

    def actualizar_identidad(self):
        for campo, valor in claves_identidad(self).items():
            setattr(self, campo, valor)

    def validar_rut(self):
        if not self.rut:
            self.rut = None
            return
        otras = Cliente.objects.exclude(pk=self.pk)
        if (
            not self._state.adding
            and Cliente.objects.filter(pk=self.pk, rut=self.rut).exists()
        ):
            # Una edición ajena al RUT conserva el dato histórico tal como estaba.
            return
        rut = normalizar_rut(self.rut)
        if not rut:
            raise ValidationError("Revisa el dígito verificador del RUT.")
        if otras.filter(rut_busqueda=rut).exists():
            raise ValidationError("El RUT ya está registrado para otro cliente.")
        self.rut = rut

    def clean(self):
        super().clean()
        try:
            self.validar_rut()
        except ValidationError as error:
            raise ValidationError({"rut": error}) from error
        if self.pk and (rut := normalizar_rut(self.rut)):
            if self.fichas_vinculadas.exclude(rut_busqueda__in=("", rut)).exists():
                raise ValidationError(
                    {"rut": "El RUT difiere del registrado en una ficha vinculada."}
                )

    def save(self, *args, **kwargs):
        campos = kwargs.get("update_fields")
        if campos is None:
            self.actualizar_identidad()
        elif claves := {
            clave for campo in campos for clave in CAMPOS_IDENTIDAD.get(campo, ())
        }:
            identidad = claves_identidad(self)
            for clave in claves:
                setattr(self, clave, identidad[clave])
            kwargs["update_fields"] = set(campos) | claves
        super().save(*args, **kwargs)

    @property
    def identificador(self):
        return f"Cliente #{self.pk:04d}"

    @classmethod
    def ids_del_titular(cls, pk):
        return (
            cls.objects.filter(models.Q(pk=pk) | models.Q(principal_id=pk))
            .order_by()
            .values("pk")
        )

    def titularidad_financiera(self, campo="cliente"):
        """El principal reúne sus operaciones y las de sus fichas vinculadas."""
        if self.principal_id is not None:
            return models.Q(**{f"{campo}_id": self.pk})
        return models.Q(**{f"{campo}_id__in": self.ids_del_titular(self.pk)})

    def __str__(self):
        return f"{self.nombre} ({self.rut or 'Sin RUT'})"

    @property
    def total_compras(self):
        """Calcula el total de compras del cliente"""
        total = (
            Venta.objects.filter(
                self.titularidad_financiera(), cancelada=False
            ).aggregate(Sum("total"))["total__sum"]
            or 0
        )
        return total

    @property
    def cantidad_ventas(self):
        """Cuenta la cantidad de ventas del cliente"""
        return Venta.objects.filter(
            self.titularidad_financiera(), cancelada=False
        ).count()

    @property
    def saldo_pendiente(self):
        """Calcula el saldo pendiente de cuentas por cobrar."""
        return (
            CuentaPorCobrar.objects.filter(
                self.titularidad_financiera(),
                estado__in=CuentaPorCobrar.ESTADOS_PENDIENTES,
            ).aggregate(saldo=Sum("monto_total") - Sum("monto_pagado"))["saldo"]
            or 0
        )


class ConsolidacionCliente(models.Model):
    """Constancia de una consolidación confirmada."""

    principal = models.ForeignKey(
        Cliente, on_delete=models.PROTECT, related_name="consolidaciones_recibidas"
    )
    duplicado = models.OneToOneField(
        Cliente, on_delete=models.PROTECT, related_name="consolidacion"
    )
    usuario = models.ForeignKey(User, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    motivo = models.CharField(max_length=500)
    resultado = models.JSONField()

    class Meta:
        default_permissions = ()
        permissions = (
            ("consolidar_clientes", "Puede revisar y consolidar fichas de clientes"),
        )
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(principal=models.F("duplicado"))
                & ~models.Q(motivo=""),
                name="consolidacion_cliente_distinto_y_motivo",
            ),
        ]


def numero_cuenta_por_cobrar():
    return f"CC-{uuid.uuid4().hex}"


class CuentaPorCobrar(models.Model):
    """Modelo para gestionar cuentas por cobrar (créditos a clientes)"""

    ESTADOS_PENDIENTES = ("pendiente", "parcial", "vencido")
    ESTADO_CHOICES = [
        ("pendiente", "Pendiente"),
        ("parcial", "Pago Parcial"),
        ("pagado", "Pagado"),
        ("vencido", "Vencido"),
        ("cancelado", "Cancelado"),
    ]

    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        related_name="cuentas_por_cobrar",
        verbose_name="Cliente",
    )
    venta = models.ForeignKey(
        Venta,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cuenta_por_cobrar",
        verbose_name="Venta Relacionada",
    )
    numero_documento = models.CharField(
        max_length=50,
        unique=True,
        default=numero_cuenta_por_cobrar,
        verbose_name="Número de Documento",
    )
    fiado_seguro = models.BooleanField(default=False, editable=False)
    monto_total = models.DecimalField(
        max_digits=12, decimal_places=0, verbose_name="Monto Total"
    )
    monto_pagado = models.DecimalField(
        max_digits=12, decimal_places=0, default=0, verbose_name="Monto Pagado"
    )
    fecha_emision = models.DateField(verbose_name="Fecha de Emisión")
    fecha_vencimiento = models.DateField(
        null=True, blank=True, verbose_name="Fecha de Vencimiento"
    )
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default="pendiente",
        verbose_name="Estado",
    )
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    fecha_creacion = models.DateTimeField(
        auto_now_add=True, verbose_name="Fecha de Creación"
    )

    class Meta:
        verbose_name = "Cuenta por Cobrar"
        verbose_name_plural = "Cuentas por Cobrar"
        permissions = (
            ("consultar_cuentas_por_cobrar", "Puede consultar cuentas por cobrar"),
        )
        constraints = [
            models.UniqueConstraint(
                fields=["venta"],
                condition=models.Q(fiado_seguro=True),
                name="fiado_una_deuda_por_venta",
            ),
            models.CheckConstraint(
                condition=models.Q(fiado_seguro=False)
                | (
                    models.Q(
                        venta__isnull=False, monto_total__gt=0, monto_pagado__gte=0
                    )
                    & (
                        models.Q(estado__in=["pendiente", "cancelado"], monto_pagado=0)
                        | models.Q(
                            estado="parcial",
                            monto_pagado__gt=0,
                            monto_pagado__lt=models.F("monto_total"),
                        )
                        | models.Q(
                            estado="pagado", monto_pagado=models.F("monto_total")
                        )
                    )
                ),
                name="fiado_saldo_estado_coherentes",
            ),
        ]
        ordering = ["-fecha_emision"]
        indexes = [
            models.Index(fields=["cliente", "estado"]),
            models.Index(fields=["fecha_vencimiento"]),
            models.Index(fields=["estado", "fecha_vencimiento"]),
        ]

    def __str__(self):
        return f"{self.numero_documento} - {self.cliente.nombre} - ${self.monto_total:,.0f}"

    @property
    def saldo_pendiente(self):
        return 0 if self.estado == "cancelado" else self.monto_total - self.monto_pagado

    @property
    def esta_vencida(self):
        from .historial_ventas import SANTIAGO
        from django.utils import timezone

        return (
            self.fecha_vencimiento is not None
            and self.estado in self.ESTADOS_PENDIENTES
            and self.saldo_pendiente > 0
            and self.fecha_vencimiento < timezone.localdate(timezone=SANTIAGO)
        )


class PagoCliente(models.Model):
    """Modelo para registrar pagos de clientes"""

    METODOS_ABONO = ("efectivo", "tarjeta", "transferencia")
    METODO_PAGO_CHOICES = [
        ("efectivo", "Efectivo"),
        ("transferencia", "Transferencia"),
        ("cheque", "Cheque"),
        ("tarjeta", "Tarjeta"),
        ("otro", "Otro"),
    ]

    cuenta_por_cobrar = models.ForeignKey(
        CuentaPorCobrar,
        on_delete=models.PROTECT,
        related_name="pagos",
        verbose_name="Cuenta por Cobrar",
    )
    monto = models.DecimalField(max_digits=12, decimal_places=0, verbose_name="Monto")
    fecha_pago = models.DateField(verbose_name="Fecha de Pago")
    metodo_pago = models.CharField(
        max_length=20,
        choices=METODO_PAGO_CHOICES,
        default="efectivo",
        verbose_name="Método de Pago",
    )
    referencia = models.CharField(
        max_length=200,
        blank=True,
        null=True,
        verbose_name="Referencia",
        help_text="Número de cheque, transferencia, etc.",
    )
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    usuario = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, verbose_name="Registrado por"
    )
    sesion_caja = models.ForeignKey(
        "SesionCaja",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="abonos",
    )
    clave = models.UUIDField(null=True, blank=True, editable=False)
    fecha_registro = models.DateTimeField(
        auto_now_add=True, verbose_name="Fecha de Registro"
    )

    class Meta:
        verbose_name = "Pago de Cliente"
        verbose_name_plural = "Pagos de Clientes"
        permissions = (("registrar_abono", "Puede registrar abonos de clientes"),)
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "clave"],
                condition=models.Q(clave__isnull=False),
                name="abono_clave_por_usuario",
            ),
            models.CheckConstraint(
                condition=models.Q(clave__isnull=True, sesion_caja__isnull=True)
                | models.Q(
                    clave__isnull=False,
                    sesion_caja__isnull=False,
                    usuario__isnull=False,
                    monto__gt=0,
                    metodo_pago__in=["efectivo", "tarjeta", "transferencia"],
                ),
                name="abono_seguro_datos_completos",
            ),
        ]
        ordering = ["-fecha_pago"]
        indexes = [
            models.Index(fields=["cuenta_por_cobrar", "fecha_pago"]),
        ]

    def __str__(self):
        return f"Pago ${self.monto:,.0f} - {self.cuenta_por_cobrar.cliente.nombre} - {self.fecha_pago}"


class Almacen(models.Model):
    """Modelo para gestionar múltiples almacenes/sucursales"""
    nombre = models.CharField(max_length=200, verbose_name="Nombre del Almacén")
    codigo = models.CharField(max_length=20, unique=True, verbose_name="Código", help_text="Código único del almacén")
    direccion = models.TextField(blank=True, null=True, verbose_name="Dirección")
    telefono = models.CharField(max_length=50, blank=True, null=True, verbose_name="Teléfono")
    responsable = models.CharField(max_length=200, blank=True, null=True, verbose_name="Responsable")
    activo = models.BooleanField(default=True, verbose_name="Activo")
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Almacén"
        verbose_name_plural = "Almacenes"
        ordering = ['nombre']
        indexes = [
            models.Index(fields=['codigo']),
            models.Index(fields=['activo']),
        ]
    
    def __str__(self):
        return f"{self.nombre} ({self.codigo})"


class StockAlmacen(models.Model):
    """Modelo para gestionar stock por almacén"""
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='stock_almacenes', verbose_name="Producto")
    almacen = models.ForeignKey(Almacen, on_delete=models.CASCADE, related_name='stock_productos', verbose_name="Almacén")
    cantidad = models.IntegerField(default=0, validators=[MinValueValidator(0)], verbose_name="Cantidad")
    stock_minimo = models.IntegerField(default=10, validators=[MinValueValidator(0)], verbose_name="Stock Mínimo")
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualización")
    
    class Meta:
        verbose_name = "Stock por Almacén"
        verbose_name_plural = "Stocks por Almacén"
        unique_together = ['producto', 'almacen']
        indexes = [
            models.Index(fields=['almacen', 'producto']),
            models.Index(fields=['cantidad']),
        ]
    
    def __str__(self):
        return f"{self.producto.nombre} - {self.almacen.nombre}: {self.cantidad}"
    
    @property
    def stock_bajo(self):
        """Indica si el stock está por debajo del mínimo"""
        return self.cantidad <= self.stock_minimo


class Transferencia(models.Model):
    """Modelo para transferencias entre almacenes"""
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('en_transito', 'En Tránsito'),
        ('completada', 'Completada'),
        ('cancelada', 'Cancelada'),
    ]
    
    numero_transferencia = models.CharField(max_length=50, unique=True, verbose_name="Número de Transferencia")
    almacen_origen = models.ForeignKey(Almacen, on_delete=models.CASCADE, related_name='transferencias_salida', verbose_name="Almacén Origen")
    almacen_destino = models.ForeignKey(Almacen, on_delete=models.CASCADE, related_name='transferencias_entrada', verbose_name="Almacén Destino")
    fecha_solicitud = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Solicitud")
    fecha_transferencia = models.DateTimeField(blank=True, null=True, verbose_name="Fecha de Transferencia")
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente', verbose_name="Estado")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Usuario")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Transferencia"
        verbose_name_plural = "Transferencias"
        ordering = ['-fecha_solicitud']
        indexes = [
            models.Index(fields=['almacen_origen', 'estado']),
            models.Index(fields=['almacen_destino', 'estado']),
        ]
    
    def __str__(self):
        return f"Transferencia #{self.numero_transferencia} - {self.almacen_origen} → {self.almacen_destino}"
    
    def save(self, *args, **kwargs):
        if not self.numero_transferencia:
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
            self.numero_transferencia = f"TRF-{timestamp}"
        super().save(*args, **kwargs)


class ItemTransferencia(models.Model):
    """Items de una transferencia"""
    transferencia = models.ForeignKey(Transferencia, on_delete=models.CASCADE, related_name='items', verbose_name="Transferencia")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, verbose_name="Producto")
    cantidad = models.IntegerField(validators=[MinValueValidator(1)], verbose_name="Cantidad")
    cantidad_enviada = models.IntegerField(default=0, verbose_name="Cantidad Enviada")
    cantidad_recibida = models.IntegerField(default=0, verbose_name="Cantidad Recibida")
    
    class Meta:
        verbose_name = "Item de Transferencia"
        verbose_name_plural = "Items de Transferencia"
    
    def __str__(self):
        return f"{self.producto.nombre} - {self.cantidad} unidades"


class OrdenCompra(models.Model):
    """Modelo para órdenes de compra a proveedores"""
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('parcial', 'Parcialmente Recibida'),
        ('completada', 'Completada'),
        ('cancelada', 'Cancelada'),
    ]
    
    numero_orden = models.CharField(max_length=50, unique=True, verbose_name="Número de Orden")
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE, related_name='ordenes_compra', verbose_name="Proveedor")
    fecha_orden = models.DateField(verbose_name="Fecha de Orden")
    fecha_esperada = models.DateField(verbose_name="Fecha Esperada de Recepción")
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente', verbose_name="Estado")
    subtotal = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Subtotal")
    descuento = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Descuento")
    total = models.DecimalField(max_digits=12, decimal_places=0, default=0, verbose_name="Total")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Creado por")
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    
    class Meta:
        verbose_name = "Orden de Compra"
        verbose_name_plural = "Órdenes de Compra"
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['proveedor', 'estado']),
            models.Index(fields=['fecha_orden']),
        ]
    
    def __str__(self):
        return f"OC #{self.numero_orden} - {self.proveedor.nombre} - ${self.total:,.0f}"
    
    def save(self, *args, **kwargs):
        if not self.numero_orden:
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
            self.numero_orden = f"OC-{timestamp}"
        super().save(*args, **kwargs)


class ItemOrdenCompra(models.Model):
    """Items de una orden de compra"""
    orden = models.ForeignKey(OrdenCompra, on_delete=models.CASCADE, related_name='items', verbose_name="Orden de Compra")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, verbose_name="Producto")
    cantidad = models.IntegerField(validators=[MinValueValidator(1)], verbose_name="Cantidad Solicitada")
    cantidad_recibida = models.IntegerField(default=0, verbose_name="Cantidad Recibida")
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=0, verbose_name="Precio Unitario")
    subtotal = models.DecimalField(max_digits=10, decimal_places=0, default=0, verbose_name="Subtotal")
    
    class Meta:
        verbose_name = "Item de Orden de Compra"
        verbose_name_plural = "Items de Orden de Compra"
    
    def __str__(self):
        return f"{self.producto.nombre} - {self.cantidad} x ${self.precio_unitario}"
    
    def save(self, *args, **kwargs):
        self.subtotal = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)


class RecepcionMercancia(models.Model):
    """Modelo para recepción de mercancía de órdenes de compra"""
    orden_compra = models.ForeignKey(OrdenCompra, on_delete=models.CASCADE, related_name='recepciones', verbose_name="Orden de Compra")
    almacen = models.ForeignKey(Almacen, on_delete=models.CASCADE, verbose_name="Almacén de Recepción")
    fecha_recepcion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Recepción")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Recibido por")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Recepción de Mercancía"
        verbose_name_plural = "Recepciones de Mercancía"
        ordering = ['-fecha_recepcion']
    
    def __str__(self):
        return f"Recepción OC #{self.orden_compra.numero_orden} - {self.fecha_recepcion.strftime('%d/%m/%Y')}"

# ========== MODELOS PARA MEJORAS ==========

class HistorialBusqueda(models.Model):
    """Modelo para guardar el historial de búsquedas del usuario"""
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='busquedas')
    query = models.CharField(max_length=255, verbose_name="Búsqueda")
    tipo = models.CharField(
        max_length=20,
        choices=[
            ('producto', 'Producto'),
            ('cliente', 'Cliente'),
            ('venta', 'Venta'),
            ('cotizacion', 'Cotización'),
            ('global', 'Búsqueda Global'),
        ],
        default='global',
        verbose_name="Tipo"
    )
    resultados = models.IntegerField(default=0, verbose_name="Cantidad de Resultados")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    
    class Meta:
        verbose_name = "Historial de Búsqueda"
        verbose_name_plural = "Historial de Búsquedas"
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['usuario', '-fecha']),
            models.Index(fields=['query']),
        ]
    
    def __str__(self):
        return f"{self.usuario.username} - {self.query} - {self.fecha}"

class LogAccion(models.Model):
    """Modelo para logs detallados de acciones del usuario"""
    TIPO_ACCION = [
        ('crear', 'Crear'),
        ('editar', 'Editar'),
        ('eliminar', 'Eliminar'),
        ('ver', 'Ver'),
        ('exportar', 'Exportar'),
        ('imprimir', 'Imprimir'),
        ('login', 'Iniciar Sesión'),
        ('logout', 'Cerrar Sesión'),
        ('buscar', 'Buscar'),
        ('otro', 'Otro'),
    ]
    
    MODULO_CHOICES = [
        ('producto', 'Producto'),
        ('cliente', 'Cliente'),
        ('venta', 'Venta'),
        ('cotizacion', 'Cotización'),
        ('factura', 'Factura'),
        ('proveedor', 'Proveedor'),
        ('almacen', 'Almacén'),
        ('compra', 'Compra'),
        ('usuario', 'Usuario'),
        ('sistema', 'Sistema'),
    ]
    
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='acciones')
    tipo_accion = models.CharField(max_length=20, choices=TIPO_ACCION, verbose_name="Tipo de Acción")
    modulo = models.CharField(max_length=20, choices=MODULO_CHOICES, verbose_name="Módulo")
    objeto_id = models.IntegerField(null=True, blank=True, verbose_name="ID del Objeto")
    objeto_tipo = models.CharField(max_length=100, blank=True, null=True, verbose_name="Tipo de Objeto")
    descripcion = models.TextField(verbose_name="Descripción")
    datos_anteriores = models.JSONField(null=True, blank=True, verbose_name="Datos Anteriores")
    datos_nuevos = models.JSONField(null=True, blank=True, verbose_name="Datos Nuevos")
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name="Dirección IP")
    user_agent = models.TextField(blank=True, null=True, verbose_name="User Agent")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    
    class Meta:
        verbose_name = "Log de Acción"
        verbose_name_plural = "Logs de Acciones"
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['usuario', '-fecha']),
            models.Index(fields=['modulo', 'tipo_accion']),
            models.Index(fields=['-fecha']),
        ]
    
    def __str__(self):
        return f"{self.get_tipo_accion_display()} - {self.get_modulo_display()} - {self.usuario} - {self.fecha}"

class NotificacionUsuario(models.Model):
    """Modelo para notificaciones del usuario"""
    TIPO_NOTIFICACION = [
        ("stock_bajo", "Stock Bajo"),
        ("cuenta_vencida", "Cuenta Vencida"),
        ("orden_pendiente", "Orden Pendiente"),
        ("sistema", "Sistema"),
        ("soporte_admin", "Mesa de ayuda"),
        ("soporte_propio", "Mesa de ayuda"),
        ("info", "Información"),
        ("warning", "Advertencia"),
        ("error", "Error"),
    ]
    
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notificaciones')
    tipo = models.CharField(max_length=20, choices=TIPO_NOTIFICACION, verbose_name="Tipo")
    titulo = models.CharField(max_length=200, verbose_name="Título")
    mensaje = models.TextField(verbose_name="Mensaje")
    leida = models.BooleanField(default=False, verbose_name="Leída")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    url_relacionada = models.CharField(max_length=500, blank=True, null=True, verbose_name="URL Relacionada")
    datos_adicionales = models.JSONField(null=True, blank=True, verbose_name="Datos Adicionales")
    
    class Meta:
        verbose_name = "Notificación"
        verbose_name_plural = "Notificaciones"
        ordering = ['-fecha', 'leida']
        indexes = [
            models.Index(fields=['usuario', 'leida', '-fecha']),
        ]
    
    def __str__(self):
        return f"{self.titulo} - {self.usuario.username} - {self.fecha}"


# ==================== NUEVOS MODELOS PARA MEJORAS ====================

class HistorialPrecio(models.Model):
    """Modelo para registrar el historial de cambios de precio de productos"""
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='historial_precios', verbose_name="Producto")
    precio_anterior = models.DecimalField(max_digits=10, decimal_places=0, verbose_name="Precio Anterior")
    precio_nuevo = models.DecimalField(max_digits=10, decimal_places=0, verbose_name="Precio Nuevo")
    precio_compra_anterior = models.DecimalField(max_digits=10, decimal_places=0, blank=True, null=True, verbose_name="Precio Compra Anterior")
    precio_compra_nuevo = models.DecimalField(max_digits=10, decimal_places=0, blank=True, null=True, verbose_name="Precio Compra Nuevo")
    precio_promo_anterior = models.DecimalField(max_digits=10, decimal_places=0, blank=True, null=True, verbose_name="Precio Promo Anterior")
    precio_promo_nuevo = models.DecimalField(max_digits=10, decimal_places=0, blank=True, null=True, verbose_name="Precio Promo Nuevo")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Usuario")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    motivo = models.CharField(max_length=200, blank=True, null=True, verbose_name="Motivo del Cambio")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Historial de Precio"
        verbose_name_plural = "Historial de Precios"
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['producto', '-fecha']),
            models.Index(fields=['-fecha']),
        ]
    
    def __str__(self):
        cambio = float(self.precio_nuevo) - float(self.precio_anterior)
        signo = "+" if cambio >= 0 else ""
        return f"{self.producto.nombre}: ${self.precio_anterior:,} → ${self.precio_nuevo:,} ({signo}${abs(cambio):,})"
    
    @property
    def diferencia(self):
        """Calcula la diferencia entre precio nuevo y anterior"""
        return float(self.precio_nuevo) - float(self.precio_anterior)
    
    @property
    def porcentaje_cambio(self):
        """Calcula el porcentaje de cambio"""
        if float(self.precio_anterior) == 0:
            return 0
        return ((float(self.precio_nuevo) - float(self.precio_anterior)) / float(self.precio_anterior)) * 100


class AjusteInventario(models.Model):
    """Modelo para ajustes de inventario con aprobación"""
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('aprobado', 'Aprobado'),
        ('rechazado', 'Rechazado'),
    ]
    
    TIPO_AJUSTE_CHOICES = [
        ('incremento', 'Incremento'),
        ('decremento', 'Decremento'),
        ('correccion', 'Corrección'),
    ]
    
    numero_ajuste = models.CharField(max_length=50, unique=True, verbose_name="Número de Ajuste")
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='ajustes', verbose_name="Producto")
    tipo_ajuste = models.CharField(max_length=20, choices=TIPO_AJUSTE_CHOICES, verbose_name="Tipo de Ajuste")
    cantidad_anterior = models.IntegerField(verbose_name="Cantidad Anterior")
    cantidad_nueva = models.IntegerField(validators=[MinValueValidator(0)], verbose_name="Cantidad Nueva")
    diferencia = models.IntegerField(verbose_name="Diferencia", help_text="Cantidad a ajustar (positiva o negativa)")
    motivo = models.CharField(max_length=200, verbose_name="Motivo del Ajuste")
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='pendiente', verbose_name="Estado")
    solicitado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='ajustes_solicitados', verbose_name="Solicitado por")
    aprobado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='ajustes_aprobados', verbose_name="Aprobado por")
    fecha_solicitud = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Solicitud")
    fecha_aprobacion = models.DateTimeField(blank=True, null=True, verbose_name="Fecha de Aprobación")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Ajuste de Inventario"
        verbose_name_plural = "Ajustes de Inventario"
        ordering = ['-fecha_solicitud']
        indexes = [
            models.Index(fields=['producto', 'estado']),
            models.Index(fields=['estado', '-fecha_solicitud']),
        ]
    
    def __str__(self):
        return f"Ajuste #{self.numero_ajuste} - {self.producto.nombre} - {self.get_estado_display()}"
    
    def save(self, *args, **kwargs):
        if not self.numero_ajuste:
            # Generar número de ajuste automático
            ultimo_ajuste = AjusteInventario.objects.order_by('-id').first()
            numero = 1
            if ultimo_ajuste and ultimo_ajuste.numero_ajuste:
                try:
                    numero = int(ultimo_ajuste.numero_ajuste.split('-')[-1]) + 1
                except:
                    pass
            self.numero_ajuste = f"AJ-{numero:06d}"
        
        # Calcular diferencia
        self.diferencia = self.cantidad_nueva - self.cantidad_anterior
        
        super().save(*args, **kwargs)
    
    def aprobar(self, usuario_aprobador):
        """Aprueba el ajuste y actualiza el stock"""
        if self.estado != 'pendiente':
            raise ValueError('Solo se pueden aprobar ajustes pendientes')
        
        from django.utils import timezone
        from django.db import transaction
        
        with transaction.atomic():
            # Actualizar stock del producto
            self.producto.stock = self.cantidad_nueva
            self.producto.save()
            
            # Crear movimiento de stock
            MovimientoStock.objects.create(
                producto=self.producto,
                tipo='ajuste',
                cantidad=abs(self.diferencia),
                motivo='ajuste_inventario',
                stock_anterior=self.cantidad_anterior,
                stock_nuevo=self.cantidad_nueva,
                usuario=usuario_aprobador,
                notas=f'Ajuste #{self.numero_ajuste}: {self.motivo}'
            )
            
            # Actualizar estado del ajuste
            self.estado = 'aprobado'
            self.aprobado_por = usuario_aprobador
            self.fecha_aprobacion = timezone.now()
            self.save()
    
    def rechazar(self, usuario_rechazador, motivo_rechazo=None):
        """Rechaza el ajuste"""
        if self.estado != 'pendiente':
            raise ValueError('Solo se pueden rechazar ajustes pendientes')
        
        self.estado = 'rechazado'
        self.aprobado_por = usuario_rechazador
        if motivo_rechazo:
            self.notas = f"{self.notas or ''}\nRechazado: {motivo_rechazo}".strip()
        self.save()


class Devolucion(models.Model):
    """Modelo para devoluciones de ventas"""
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('procesada', 'Procesada'),
        ('rechazada', 'Rechazada'),
    ]
    
    TIPO_DEVOLUCION_CHOICES = [
        ('completa', 'Devolución Completa'),
        ('parcial', 'Devolución Parcial'),
    ]

    numero_devolucion = models.CharField(
        max_length=50, unique=True, verbose_name="Número de Devolución"
    )
    venta = models.ForeignKey(
        "Venta",
        on_delete=models.CASCADE,
        related_name="devoluciones",
        verbose_name="Venta",
    )
    cliente = models.ForeignKey(
        "Cliente",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="devoluciones",
        verbose_name="Cliente",
    )
    tipo_devolucion = models.CharField(
        max_length=20,
        choices=TIPO_DEVOLUCION_CHOICES,
        verbose_name="Tipo de Devolución",
    )
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default="pendiente",
        verbose_name="Estado",
    )
    monto_devolver = models.DecimalField(
        max_digits=10, decimal_places=0, verbose_name="Monto a Devolver"
    )
    metodo_reembolso = models.CharField(
        max_length=20,
        choices=[
            ('efectivo', 'Efectivo'),
            ('tarjeta', 'Tarjeta'),
            ('transferencia', 'Transferencia'),
            ('credito', 'Crédito en Cuenta'),
        ],
        verbose_name="Método de Reembolso"
    )
    motivo = models.CharField(max_length=200, verbose_name="Motivo de la Devolución")
    procesado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='devoluciones_procesadas', verbose_name="Procesado por")
    fecha_solicitud = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Solicitud")
    fecha_procesamiento = models.DateTimeField(blank=True, null=True, verbose_name="Fecha de Procesamiento")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Devolución"
        verbose_name_plural = "Devoluciones"
        ordering = ['-fecha_solicitud']
        indexes = [
            models.Index(fields=['venta', 'estado']),
            models.Index(fields=['estado', '-fecha_solicitud']),
        ]
    
    def __str__(self):
        return f"Devolución #{self.numero_devolucion} - Venta {self.venta.numero_venta}"
    
    def save(self, *args, **kwargs):
        if not self.numero_devolucion:
            # Generar número de devolución automático
            ultima_devolucion = Devolucion.objects.order_by('-id').first()
            numero = 1
            if ultima_devolucion and ultima_devolucion.numero_devolucion:
                try:
                    numero = int(ultima_devolucion.numero_devolucion.split('-')[-1]) + 1
                except:
                    pass
            self.numero_devolucion = f"DEV-{numero:06d}"
        
        super().save(*args, **kwargs)
    
    def procesar(self, usuario_procesador):
        """Procesa la devolución: actualiza stock y maneja reembolso"""
        if self.estado != 'pendiente':
            raise ValueError('Solo se pueden procesar devoluciones pendientes')
        
        if self.metodo_reembolso == "credito":
            raise ValueError("Una devolución de crédito requiere reversión financiera.")

        from django.utils import timezone
        from django.db import transaction
        
        with transaction.atomic():
            # Obtener items de la devolución (no todos los de la venta)
            items_devolucion = self.items.all()
            
            # Actualizar stock de productos devueltos
            for item_devolucion in items_devolucion:
                producto = item_devolucion.item_venta.producto
                stock_anterior = producto.stock
                producto.stock += item_devolucion.cantidad
                producto.save()
                
                # Crear movimiento de stock
                MovimientoStock.objects.create(
                    producto=producto,
                    tipo='devolucion',
                    cantidad=item_devolucion.cantidad,
                    motivo='devolucion_cliente',
                    stock_anterior=stock_anterior,
                    stock_nuevo=producto.stock,
                    usuario=usuario_procesador,
                    notas=f'Devolución #{self.numero_devolucion} de venta {self.venta.numero_venta}'
                )
            
            # Actualizar estado de la devolución
            self.estado = 'procesada'
            self.procesado_por = usuario_procesador
            self.fecha_procesamiento = timezone.now()
            self.save()
    
    def rechazar(self, usuario_rechazador, motivo_rechazo=None):
        """Rechaza la devolución"""
        if self.estado != 'pendiente':
            raise ValueError('Solo se pueden rechazar devoluciones pendientes')
        
        self.estado = 'rechazada'
        self.procesado_por = usuario_rechazador
        if motivo_rechazo:
            self.notas = f"{self.notas or ''}\nRechazada: {motivo_rechazo}".strip()
        self.save()


class ItemDevolucion(models.Model):
    """Items específicos de una devolución"""
    devolucion = models.ForeignKey(Devolucion, on_delete=models.CASCADE, related_name='items', verbose_name="Devolución")
    item_venta = models.ForeignKey('ItemVenta', on_delete=models.CASCADE, verbose_name="Item de Venta")
    cantidad = models.IntegerField(validators=[MinValueValidator(1)], verbose_name="Cantidad a Devolver")
    motivo = models.CharField(max_length=200, blank=True, null=True, verbose_name="Motivo Específico")
    
    class Meta:
        verbose_name = "Item de Devolución"
        verbose_name_plural = "Items de Devolución"
    
    def __str__(self):
        return f"{self.item_venta.producto.nombre} - {self.cantidad} unidades"


class ReporteProgramado(models.Model):
    """Modelo para reportes programados por email"""
    FRECUENCIA_CHOICES = [
        ('diario', 'Diario'),
        ('semanal', 'Semanal'),
        ('mensual', 'Mensual'),
        ('personalizado', 'Personalizado'),
    ]
    
    TIPO_REPORTE_CHOICES = [
        ('ventas', 'Reporte de Ventas'),
        ('inventario', 'Reporte de Inventario'),
        ('stock_bajo', 'Productos con Stock Bajo'),
        ('cuentas_cobrar', 'Cuentas por Cobrar'),
        ('completo', 'Reporte Completo'),
    ]
    
    FORMATO_CHOICES = [
        ('pdf', 'PDF'),
        ('excel', 'Excel'),
        ('csv', 'CSV'),
    ]
    
    nombre = models.CharField(max_length=200, verbose_name="Nombre del Reporte")
    tipo_reporte = models.CharField(max_length=50, choices=TIPO_REPORTE_CHOICES, verbose_name="Tipo de Reporte")
    formato = models.CharField(max_length=10, choices=FORMATO_CHOICES, default='pdf', verbose_name="Formato")
    frecuencia = models.CharField(max_length=20, choices=FRECUENCIA_CHOICES, verbose_name="Frecuencia")
    dia_semana = models.IntegerField(blank=True, null=True, verbose_name="Día de la Semana", help_text="0=Lunes, 6=Domingo (solo para semanal)")
    dia_mes = models.IntegerField(blank=True, null=True, verbose_name="Día del Mes", help_text="1-31 (solo para mensual)")
    hora_envio = models.TimeField(verbose_name="Hora de Envío", default='09:00')
    destinatarios = models.TextField(verbose_name="Destinatarios", help_text="Emails separados por comas")
    activo = models.BooleanField(default=True, verbose_name="Activo")
    creado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='reportes_programados', verbose_name="Creado por")
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    ultimo_envio = models.DateTimeField(blank=True, null=True, verbose_name="Último Envío")
    proximo_envio = models.DateTimeField(blank=True, null=True, verbose_name="Próximo Envío")
    parametros = models.JSONField(blank=True, null=True, verbose_name="Parámetros Adicionales", help_text="Filtros, rangos de fechas, etc.")
    
    class Meta:
        verbose_name = "Reporte Programado"
        verbose_name_plural = "Reportes Programados"
        ordering = ['nombre']
        indexes = [
            models.Index(fields=['activo', 'proximo_envio']),
        ]
    
    def __str__(self):
        return f"{self.nombre} - {self.get_frecuencia_display()}"
    
    def calcular_proximo_envio(self):
        """Calcula la próxima fecha de envío basada en la frecuencia"""
        from django.utils import timezone
        from datetime import timedelta
        import calendar
        
        ahora = timezone.now()
        fecha_base = ahora.date()
        hora = self.hora_envio
        
        if self.frecuencia == 'diario':
            # Mañana a la hora especificada
            proximo = timezone.make_aware(timezone.datetime.combine(fecha_base + timedelta(days=1), hora))
        elif self.frecuencia == 'semanal':
            # Próximo día de la semana especificado
            dia_actual = ahora.weekday()
            dia_objetivo = self.dia_semana if self.dia_semana is not None else 0
            dias_restantes = (dia_objetivo - dia_actual) % 7
            if dias_restantes == 0:
                dias_restantes = 7  # Si es hoy, programar para la próxima semana
            proximo = timezone.make_aware(timezone.datetime.combine(fecha_base + timedelta(days=dias_restantes), hora))
        elif self.frecuencia == 'mensual':
            # Día del mes especificado
            dia_objetivo = self.dia_mes if self.dia_mes is not None else 1
            # Si el día ya pasó este mes, programar para el próximo mes
            if fecha_base.day >= dia_objetivo:
                # Próximo mes
                if fecha_base.month == 12:
                    proximo_mes = fecha_base.replace(year=fecha_base.year + 1, month=1, day=dia_objetivo)
                else:
                    proximo_mes = fecha_base.replace(month=fecha_base.month + 1, day=dia_objetivo)
            else:
                # Este mes
                proximo_mes = fecha_base.replace(day=dia_objetivo)
            proximo = timezone.make_aware(timezone.datetime.combine(proximo_mes, hora))
        else:
            # Personalizado - usar próximo_envio manual
            proximo = self.proximo_envio or ahora + timedelta(days=1)
        
        return proximo
    
    def save(self, *args, **kwargs):
        if not self.proximo_envio:
            self.proximo_envio = self.calcular_proximo_envio()
        super().save(*args, **kwargs)


# ========== MODELOS PARA CONTROL DE LOTES/SERIES ==========

class Lote(models.Model):
    """
    Modelo para control de lotes y series de productos
    Útil para productos perecederos o con trazabilidad
    """
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='lotes', verbose_name="Producto")
    numero_lote = models.CharField(max_length=100, verbose_name="Número de Lote/Serie", help_text="Código único del lote")
    fecha_fabricacion = models.DateField(blank=True, null=True, verbose_name="Fecha de Fabricación")
    fecha_vencimiento = models.DateField(blank=True, null=True, verbose_name="Fecha de Vencimiento")
    cantidad_inicial = models.IntegerField(default=0, verbose_name="Cantidad Inicial")
    cantidad_actual = models.IntegerField(default=0, verbose_name="Cantidad Actual")
    almacen = models.ForeignKey('Almacen', on_delete=models.SET_NULL, null=True, blank=True, related_name='lotes', verbose_name="Almacén")
    ubicacion = models.CharField(max_length=200, blank=True, null=True, verbose_name="Ubicación", help_text="Ubicación específica dentro del almacén")
    proveedor = models.ForeignKey('Proveedor', on_delete=models.SET_NULL, null=True, blank=True, related_name='lotes', verbose_name="Proveedor")
    fecha_recepcion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Recepción")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    activo = models.BooleanField(default=True, verbose_name="Activo")
    
    class Meta:
        verbose_name = "Lote"
        verbose_name_plural = "Lotes"
        ordering = ['-fecha_recepcion']
        unique_together = [['producto', 'numero_lote']]  # Un lote único por producto
        indexes = [
            models.Index(fields=['producto', 'numero_lote']),
            models.Index(fields=['fecha_vencimiento']),
            models.Index(fields=['activo']),
        ]
    
    def __str__(self):
        return f"Lote {self.numero_lote} - {self.producto.nombre} ({self.cantidad_actual}/{self.cantidad_inicial})"
    
    @property
    def esta_vencido(self):
        """Verifica si el lote está vencido"""
        if not self.fecha_vencimiento:
            return False
        from django.utils import timezone
        return timezone.now().date() > self.fecha_vencimiento
    
    @property
    def dias_para_vencer(self):
        """Calcula días restantes para vencer"""
        if not self.fecha_vencimiento:
            return None
        from django.utils import timezone
        delta = self.fecha_vencimiento - timezone.now().date()
        return delta.days
    
    @property
    def porcentaje_disponible(self):
        """Calcula el porcentaje de stock disponible"""
        if self.cantidad_inicial == 0:
            return 0
        return (self.cantidad_actual / self.cantidad_inicial) * 100


class MovimientoLote(models.Model):
    """
    Registra movimientos de stock por lote
    """
    TIPO_CHOICES = [
        ('entrada', 'Entrada'),
        ('salida', 'Salida'),
        ('ajuste', 'Ajuste'),
        ('transferencia', 'Transferencia'),
    ]
    
    lote = models.ForeignKey(Lote, on_delete=models.CASCADE, related_name='movimientos', verbose_name="Lote")
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, verbose_name="Tipo de Movimiento")
    cantidad = models.IntegerField(verbose_name="Cantidad")
    motivo = models.CharField(max_length=200, blank=True, null=True, verbose_name="Motivo")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Usuario")
    venta = models.ForeignKey('Venta', on_delete=models.SET_NULL, null=True, blank=True, related_name='movimientos_lote', verbose_name="Venta")
    ajuste = models.ForeignKey('AjusteInventario', on_delete=models.SET_NULL, null=True, blank=True, related_name='movimientos_lote', verbose_name="Ajuste")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha")
    notas = models.TextField(blank=True, null=True, verbose_name="Notas")
    
    class Meta:
        verbose_name = "Movimiento de Lote"
        verbose_name_plural = "Movimientos de Lotes"
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['lote', '-fecha']),
            models.Index(fields=['tipo']),
        ]
    
    def __str__(self):
        return f"{self.get_tipo_display()} - Lote {self.lote.numero_lote} - {self.cantidad} unidades"


# ========== MODELOS PARA MULTI-MONEDA ==========

class Moneda(models.Model):
    """
    Modelo para gestionar múltiples monedas
    """
    codigo = models.CharField(max_length=3, unique=True, verbose_name="Código", help_text="Código ISO (ej: USD, CLP, EUR)")
    nombre = models.CharField(max_length=100, verbose_name="Nombre", help_text="Nombre completo de la moneda")
    simbolo = models.CharField(max_length=10, verbose_name="Símbolo", help_text="Símbolo de la moneda (ej: $, €, £)")
    tasa_cambio = models.DecimalField(max_digits=12, decimal_places=4, default=1.0, verbose_name="Tasa de Cambio", help_text="Tasa respecto a la moneda base")
    es_base = models.BooleanField(default=False, verbose_name="Moneda Base", help_text="Moneda base del sistema")
    activa = models.BooleanField(default=True, verbose_name="Activa")
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualización")
    
    class Meta:
        verbose_name = "Moneda"
        verbose_name_plural = "Monedas"
        ordering = ['codigo']
        indexes = [
            models.Index(fields=['codigo']),
            models.Index(fields=['activa']),
        ]
    
    def __str__(self):
        return f"{self.codigo} - {self.nombre}"
    
    def save(self, *args, **kwargs):
        # Si se marca como base, desmarcar las demás
        if self.es_base:
            Moneda.objects.filter(es_base=True).exclude(pk=self.pk).update(es_base=False)
        super().save(*args, **kwargs)
    
    def convertir_a_moneda_base(self, monto):
        """Convierte un monto a la moneda base"""
        if self.es_base:
            return monto
        return monto * self.tasa_cambio
    
    def convertir_desde_moneda_base(self, monto):
        """Convierte un monto desde la moneda base"""
        if self.es_base:
            return monto
        if self.tasa_cambio == 0:
            return 0
        return monto / self.tasa_cambio


class CambioMoneda(models.Model):
    """
    Historial de cambios de tasa de cambio
    """
    moneda = models.ForeignKey(Moneda, on_delete=models.CASCADE, related_name='cambios', verbose_name="Moneda")
    tasa_anterior = models.DecimalField(max_digits=12, decimal_places=4, verbose_name="Tasa Anterior")
    tasa_nueva = models.DecimalField(max_digits=12, decimal_places=4, verbose_name="Tasa Nueva")
    fecha = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Cambio")
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Usuario")
    motivo = models.CharField(max_length=200, blank=True, null=True, verbose_name="Motivo")
    
    class Meta:
        verbose_name = "Cambio de Moneda"
        verbose_name_plural = "Cambios de Moneda"
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['moneda', '-fecha']),
        ]
    
    def __str__(self):
        return f"{self.moneda.codigo} - {self.tasa_anterior} → {self.tasa_nueva}"


# ========== MODELO PARA DASHBOARD PERSONALIZABLE ==========

class WidgetDashboard(models.Model):
    """
    Widgets personalizables para el dashboard
    """
    TIPO_CHOICES = [
        ('estadisticas', 'Estadísticas Generales'),
        ('productos_stock_bajo', 'Productos Stock Bajo'),
        ('ventas_recientes', 'Ventas Recientes'),
        ('grafico_ventas', 'Gráfico de Ventas'),
        ('grafico_productos', 'Gráfico de Productos'),
        ('notificaciones', 'Notificaciones'),
        ('calendario', 'Calendario'),
    ]
    
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='widgets_dashboard', verbose_name="Usuario")
    tipo = models.CharField(max_length=50, choices=TIPO_CHOICES, verbose_name="Tipo de Widget")
    titulo = models.CharField(max_length=200, verbose_name="Título")
    posicion_x = models.IntegerField(default=0, verbose_name="Posición X")
    posicion_y = models.IntegerField(default=0, verbose_name="Posición Y")
    ancho = models.IntegerField(default=4, verbose_name="Ancho", help_text="Columnas (1-12)")
    alto = models.IntegerField(default=3, verbose_name="Alto", help_text="Filas")
    visible = models.BooleanField(default=True, verbose_name="Visible")
    configuracion = models.JSONField(default=dict, blank=True, verbose_name="Configuración", help_text="Configuración adicional del widget en formato JSON")
    orden = models.IntegerField(default=0, verbose_name="Orden")
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualización")
    
    class Meta:
        verbose_name = "Widget de Dashboard"
        verbose_name_plural = "Widgets de Dashboard"
        ordering = ['usuario', 'orden', 'posicion_y', 'posicion_x']
        indexes = [
            models.Index(fields=['usuario', 'visible']),
        ]
    
    def __str__(self):
        return f"{self.usuario.username} - {self.get_tipo_display()}"


class AnulacionVenta(models.Model):
    """Auditoría de una anulación nueva. Las ventas históricas pueden carecer de ella."""

    venta = models.OneToOneField(
        Venta, on_delete=models.PROTECT, related_name="anulacion"
    )
    usuario = models.ForeignKey(User, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    motivo = models.CharField(max_length=250)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=~models.Q(motivo=""), name="anulacion_venta_motivo_no_vacio"
            ),
        )


class BloqueoCaja(models.Model):
    """Fila común a todas las operaciones, incluso en ausencia de una sesión."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)

    class Meta:
        default_permissions = ()
        constraints = (
            models.CheckConstraint(condition=models.Q(id=1), name="caja_bloqueo_unico"),
        )


class SesionCaja(models.Model):
    propietario = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, related_name="cajas_propias"
    )
    abierta_en = models.DateTimeField(auto_now_add=True)
    abierta_por = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="cajas_abiertas"
    )
    efectivo_inicial = models.PositiveBigIntegerField()
    observaciones_apertura = models.CharField(max_length=500, blank=True)
    clave_apertura = models.UUIDField()
    version_resumen = models.UUIDField(default=uuid.uuid4, editable=False)

    cerrada_en = models.DateTimeField(null=True)
    cerrada_por = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, related_name="cajas_cerradas"
    )
    efectivo_contado = models.PositiveBigIntegerField(null=True)
    observaciones_cierre = models.CharField(max_length=500, blank=True)
    clave_cierre = models.UUIDField(null=True)
    resumen_cierre = models.JSONField(null=True)

    class Meta:
        default_permissions = ()
        permissions = (
            ("consultar_caja", "Puede consultar la caja activa"),
            ("abrir_caja", "Puede abrir caja"),
            ("registrar_movimiento_caja", "Puede registrar ingresos y retiros de caja"),
            ("cerrar_caja", "Puede cerrar caja"),
            ("consultar_cierres_caja", "Puede consultar cierres históricos de caja"),
            ("supervisar_cajas", "Puede consultar cajas de otros usuarios"),
        )
        constraints = (
            models.UniqueConstraint(
                fields=["propietario"],
                condition=models.Q(cerrada_en__isnull=True),
                name="caja_abierta_por_propietario",
            ),
            models.CheckConstraint(
                condition=models.Q(cerrada_en__isnull=False)
                | models.Q(propietario__isnull=False),
                name="caja_abierta_requiere_propietario",
            ),
            models.UniqueConstraint(
                fields=["abierta_por", "clave_apertura"],
                name="caja_clave_apertura_unica",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        cerrada_en__isnull=True,
                        cerrada_por__isnull=True,
                        efectivo_contado__isnull=True,
                        observaciones_cierre="",
                        clave_cierre__isnull=True,
                        resumen_cierre__isnull=True,
                    )
                    | models.Q(
                        cerrada_en__isnull=False,
                        cerrada_por__isnull=False,
                        efectivo_contado__isnull=False,
                        clave_cierre__isnull=False,
                        resumen_cierre__isnull=False,
                    )
                ),
                name="caja_datos_cierre_coherentes",
            ),
        )


class MovimientoCaja(models.Model):
    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        RETIRO = "retiro", "Retiro"

    sesion = models.ForeignKey(
        SesionCaja, on_delete=models.PROTECT, related_name="movimientos"
    )
    tipo = models.CharField(max_length=7, choices=Tipo.choices)
    importe = models.PositiveBigIntegerField()
    motivo = models.CharField(max_length=250)
    usuario = models.ForeignKey(User, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    clave = models.UUIDField()

    class Meta:
        default_permissions = ()
        constraints = (
            models.UniqueConstraint(
                fields=["sesion", "clave"], name="caja_movimiento_clave_unica"
            ),
            models.CheckConstraint(
                condition=models.Q(importe__gt=0), name="caja_movimiento_positivo"
            ),
            models.CheckConstraint(
                condition=~models.Q(motivo=""), name="caja_movimiento_con_motivo"
            ),
            models.CheckConstraint(
                condition=models.Q(tipo__in=["ingreso", "retiro"]),
                name="caja_movimiento_tipo_valido",
            ),
        )


class EnvioCierreCaja(models.Model):
    class TipoDocumento(models.TextChoices):
        COTIZACION = "cotizacion", "Cotización"
        VENTA = "venta", "Comprobante de venta"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        PROCESANDO = "procesando", "En procesamiento"
        ENVIADO = "enviado", "Enviado"
        RECUPERABLE = "recuperable", "Fallido · reintento programado"
        DEFINITIVO = "definitivo", "Fallido"
        INCIERTO = "incierto", "Requiere revisión"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sesion = models.ForeignKey(
        SesionCaja, on_delete=models.PROTECT, related_name="envios_cierre", null=True
    )
    tipo_documento = models.CharField(
        max_length=12, choices=TipoDocumento.choices, blank=True, default=""
    )
    documento_id = models.PositiveBigIntegerField(null=True)
    numero_documento = models.CharField(max_length=50, blank=True, default="")
    solicitante = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="correos_documentos"
    )
    clave_solicitud = models.UUIDField(null=True, unique=True, editable=False)
    pdf = models.BinaryField(null=True, max_length=512 * 1024, editable=False)
    destinatario = models.EmailField()
    comercio = models.CharField(max_length=80)
    responsable_apertura = models.CharField(max_length=150, blank=True)
    responsable_cierre = models.CharField(max_length=150, blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.PENDIENTE
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    intentos = models.PositiveIntegerField(default=0)
    limite_intentos = models.PositiveSmallIntegerField()
    intento_en = models.DateTimeField(null=True)
    proximo_intento = models.DateTimeField(null=True)
    confirmado_en = models.DateTimeField(null=True)
    error = models.CharField(max_length=32, blank=True)

    reserva = models.UUIDField(null=True, editable=False)
    reserva_hasta = models.DateTimeField(null=True)
    envio_autorizado = models.BooleanField(default=False)
    ultimo_resultado = models.CharField(max_length=32, blank=True)
    recuperado_por = models.ForeignKey(User, on_delete=models.PROTECT, null=True)
    recuperado_en = models.DateTimeField(null=True)
    recuperacion = models.CharField(max_length=16, blank=True)

    class Meta:
        default_permissions = ()
        permissions = (
            (
                "consultar_correo_cierre",
                "Puede consultar el estado de correos de cierre",
            ),
            ("recuperar_correo_cierre", "Puede recuperar correos de cierre"),
            ("solicitar_correo_documento", "Puede solicitar correos de documentos"),
            ("consultar_correo_documento", "Puede consultar correos de documentos"),
            ("recuperar_correo_documento", "Puede recuperar correos de documentos"),
        )
        constraints = (
            models.CheckConstraint(
                condition=(
                    models.Q(
                        sesion__isnull=False,
                        tipo_documento="",
                        documento_id__isnull=True,
                        clave_solicitud__isnull=True,
                        pdf__isnull=True,
                    )
                    | models.Q(
                        sesion__isnull=True,
                        tipo_documento__in=["cotizacion", "venta"],
                        documento_id__isnull=False,
                        clave_solicitud__isnull=False,
                        pdf__isnull=False,
                    )
                ),
                name="correo_documento_origen_coherente",
            ),
            models.UniqueConstraint(
                models.functions.Lower("destinatario"),
                "sesion",
                name="correo_cierre_destino_unico",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    estado__in=[
                        "pendiente",
                        "procesando",
                        "enviado",
                        "recuperable",
                        "definitivo",
                        "incierto",
                    ]
                ),
                name="correo_cierre_estado_valido",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        estado="procesando",
                        reserva__isnull=False,
                        reserva_hasta__isnull=False,
                    )
                    | (
                        ~models.Q(estado="procesando")
                        & models.Q(reserva_hasta__isnull=True)
                    )
                ),
                name="correo_cierre_reserva_coherente",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(estado="enviado", confirmado_en__isnull=False)
                    | (
                        ~models.Q(estado="enviado")
                        & models.Q(confirmado_en__isnull=True)
                    )
                ),
                name="correo_cierre_confirmacion_coherente",
            ),
        )
        indexes = (
            models.Index(
                fields=["tipo_documento", "documento_id", "destinatario", "-creado_en"],
                name="correo_documento_historial",
            ),
            models.Index(
                fields=["estado", "proximo_intento", "creado_en"],
                name="correo_cierre_disponible",
            ),
            models.Index(
                fields=["estado", "reserva_hasta"], name="correo_cierre_expira"
            ),
        )


class CuotaCorreoDocumento(models.Model):
    clave = models.CharField(max_length=70, primary_key=True)
    dia = models.DateField()
    cantidad = models.PositiveIntegerField(default=0)

    class Meta:
        default_permissions = ()


class SolicitudCorreoCierre(models.Model):
    nonce = models.UUIDField(primary_key=True, editable=False)
    vence_en = models.DateTimeField(db_index=True)

    class Meta:
        default_permissions = ()


class PreferenciasOperativas(models.Model):
    class Pantalla(models.TextChoices):
        INICIO = "inicio", "Inicio"
        PUNTO_VENTA = "punto_venta", "Punto de venta"
        PRODUCTOS = "productos", "Productos"
        VENTAS = "listar_ventas", "Mis ventas"

    usuario = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="preferencias_operativas"
    )
    pantalla_inicial = models.CharField(
        max_length=20, choices=Pantalla.choices, default=Pantalla.INICIO
    )
    loader_habilitado = models.BooleanField(default=False)
    mensaje_bienvenida = models.CharField(max_length=140, blank=True)

    class Meta:
        default_permissions = ()


class EliminacionFinanciera(models.Model):
    """Comprobante independiente de los registros financieros retirados."""

    class Tipo(models.TextChoices):
        VENTAS = "ventas", "Ventas"
        CAJAS = "cajas", "Sesiones de caja"

    id = models.UUIDField(primary_key=True, editable=False)
    usuario = models.ForeignKey(User, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    motivo = models.CharField(max_length=500)
    referencias = models.JSONField()
    cantidad = models.PositiveIntegerField()
    importe_original = models.DecimalField(max_digits=17, decimal_places=0)
    resultado = models.CharField(max_length=16, default="eliminada", editable=False)

    class Meta:
        ordering = ("-fecha", "-pk")
        default_permissions = ()
        permissions = (
            ("eliminar_ventas_definitivamente", "Puede eliminar ventas de prueba"),
            ("limpiar_sesiones_prueba", "Puede limpiar sesiones de caja de prueba"),
        )


class OperacionFinancieraRetirada(models.Model):
    """Huella de una clave ya consumida, incluso tras borrar su operación."""

    huella = models.CharField(max_length=64, primary_key=True, editable=False)

    class Meta:
        default_permissions = ()


class ImportacionProductos(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    responsable = models.ForeignKey(User, on_delete=models.CASCADE)
    creada_en = models.DateTimeField(auto_now_add=True)
    vence_en = models.DateTimeField()
    resumen = models.JSONField(null=True)
    rechazo = models.CharField(max_length=200, blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["responsable", "-creada_en"],
                name="importacion_responsable_fecha",
            )
        ]


class IntentoAutenticacion(models.Model):
    clave = models.CharField(max_length=64, primary_key=True)
    vence_en = models.DateTimeField(db_index=True)
    cantidad = models.PositiveSmallIntegerField(default=1)

    class Meta:
        default_permissions = ()


# Registra los modelos de la mesa de ayuda en la aplicación inventario.
from .models_soporte import (  # noqa: E402, F401
    AccionSoporte,
    AdjuntoSoporte,
    CupoSoporte,
    EventoSoporte,
    IncidenciaSoporte,
)
