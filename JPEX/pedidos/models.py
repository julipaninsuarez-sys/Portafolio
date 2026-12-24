"""Modelos de pedidos. Validan los datos; las reglas del recorrido están en servicios.py."""
import secrets
import uuid

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from config.formularios import en_pesos
from config.validaciones import una_linea, validar_monto_positivo, validar_telefono
from products.models import Product, Variante

LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I/L: se dictan por teléfono

EFECTIVO, TRANSFERENCIA = "efectivo", "transferencia"
FORMAS_PAGO = [(TRANSFERENCIA, "Transferencia"), (EFECTIVO, "Efectivo")]


def _codigo(prefijo):
    return f"{prefijo}-" + "".join(secrets.choice(LETRAS) for _ in range(6))


def codigo_pedido():
    return _codigo("JPX")


def codigo_arrepentimiento():
    return _codigo("AR")


class Cupon(models.Model):
    """Un código de descuento por fechas. Lo crea el Dueño."""

    codigo = models.CharField("código", max_length=20, unique=True, help_text="Por ejemplo: RECITAL20.")
    porcentaje = models.PositiveSmallIntegerField("descuento (%)", validators=[
        MinValueValidator(1, "El descuento mínimo es 1 %%."), MaxValueValidator(50, "El descuento máximo es 50 %%.")])
    desde = models.DateField(default=timezone.localdate)
    hasta = models.DateField()
    usos_maximos = models.PositiveIntegerField("usos máximos", null=True, blank=True, help_text="Vacío: sin límite.")
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "cupón"
        verbose_name_plural = "cupones"
        ordering = ["-hasta", "codigo"]

    def __str__(self):
        return f"{self.codigo} ({self.porcentaje} %)"

    def clean(self):
        errores = {}
        self.codigo = (self.codigo or "").strip().upper()
        if not self.codigo.isalnum():
            errores["codigo"] = "Usá solo letras y números, sin espacios."
        if self.desde and self.hasta and self.hasta < self.desde:
            errores["hasta"] = "El último día no puede ser anterior al primero."
        if self.usos_maximos == 0:
            errores["usos_maximos"] = "Poné 1 o más, o dejalo vacío."
        if errores:
            raise ValidationError(errores)

    @property
    def usos(self):
        return self.pedidos.exclude(estado=Pedido.CANCELADO).count()

    def motivo_no_sirve(self, hoy=None):
        """Por qué no se puede usar, o None si sirve."""
        hoy = hoy or timezone.localdate()
        if not self.activo:
            return "Ese cupón ya no está activo."
        if hoy < self.desde:
            return f"Ese cupón vale desde el {self.desde:%d/%m/%Y}."
        if hoy > self.hasta:
            return "Ese cupón ya venció."
        if self.usos_maximos and self.usos >= self.usos_maximos:
            return "Ese cupón ya se usó todas las veces que se podía."
        return None


class Pedido(models.Model):
    """Lo que alguien quiere comprar. Mientras está «nuevo» no toca el stock: lo descuenta Recepción al confirmar."""

    NUEVO, CONFIRMADO, LISTO, ENTREGADO, CANCELADO = "nuevo", "confirmado", "listo", "entregado", "cancelado"
    ESTADOS = [
        (NUEVO, "Sin responder"), (CONFIRMADO, "Confirmado"), (LISTO, "Listo para entregar"),
        (ENTREGADO, "Entregado"), (CANCELADO, "Cancelado"),
    ]
    CON_STOCK_TOMADO = (CONFIRMADO, LISTO, ENTREGADO)

    WEB, MOSTRADOR = "web", "mostrador"
    CANALES = [(WEB, "Página"), (MOSTRADOR, "Mostrador")]
    RETIRO, ENVIO = "retiro", "envio"
    ENTREGAS = [(RETIRO, "Lo retiro"), (ENVIO, "Envío a domicilio")]

    codigo = models.CharField("código", max_length=12, unique=True, default=codigo_pedido, editable=False)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # el link de seguimiento
    canal = models.CharField(max_length=10, choices=CANALES, default=WEB)
    estado = models.CharField(max_length=12, choices=ESTADOS, default=NUEVO)
    nombre = models.CharField("nombre y apellido", max_length=100)
    telefono = models.CharField("teléfono (WhatsApp)", max_length=30, blank=True, validators=[validar_telefono])
    entrega = models.CharField(max_length=8, choices=ENTREGAS, default=RETIRO)
    direccion = models.CharField("dirección", max_length=160, blank=True)
    forma_pago = models.CharField("forma de pago", max_length=14, choices=FORMAS_PAGO, default=TRANSFERENCIA)
    nota = models.CharField("algo que tengamos que saber", max_length=200, blank=True)
    cupon = models.ForeignKey(Cupon, on_delete=models.PROTECT, null=True, blank=True, related_name="pedidos")

    # Los calcula servicios.recalcular
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0, editable=False)
    descuento_pct = models.PositiveSmallIntegerField(default=0, editable=False)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0, editable=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        ordering = ["-creado", "-pk"]
        indexes = [models.Index(fields=["estado", "creado"], name="pedido_estado_fecha")]
        permissions = [("atender_tienda", "Puede atender pedidos, prendas y stock")]

    def __str__(self):
        return f"{self.codigo} de {self.nombre}"

    def clean(self):
        errores = {}
        for campo in ("nombre", "direccion", "nota"):
            setattr(self, campo, una_linea(getattr(self, campo)))
        if len(self.nombre) < 2 or not any(c.isalpha() for c in self.nombre):
            errores["nombre"] = "Escribí tu nombre y apellido."
        if self.canal == self.WEB and not self.telefono:
            errores["telefono"] = "Dejanos un teléfono para confirmarte el pedido."
        if self.entrega == self.ENVIO and len(self.direccion) < 8:
            errores["direccion"] = "Para el envío hace falta la dirección completa, con la ciudad."
        if errores:
            raise ValidationError(errores)

    def get_absolute_url(self):
        return reverse("pedidos:detalle", args=[self.pk])

    @property
    def descuento(self):
        return self.subtotal - self.total

    @property
    def cobrado(self):
        """Lo que entró menos lo que se devolvió."""
        return sum((p.monto if p.tipo == Pago.COBRO else -p.monto) for p in self.pagos.all())

    @property
    def esta_pago(self):
        return self.cobrado > 0

    @property
    def se_puede_editar(self):
        return self.estado in (self.NUEVO, self.CONFIRMADO) and not self.esta_pago


class ItemPedido(models.Model):
    """Una prenda del pedido, con el precio de ese momento: si después cambia, el pedido no."""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    variante = models.ForeignKey(Variante, on_delete=models.PROTECT, related_name="items")
    color = models.CharField(max_length=50, blank=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2, validators=[validar_monto_positivo])
    cantidad = models.PositiveSmallIntegerField(validators=[
        MinValueValidator(1, "La cantidad tiene que ser 1 o más."),
    ])
    probada_en_lab = models.BooleanField("la probó en JPEX LAB", default=False)

    class Meta:
        verbose_name = "prenda del pedido"
        verbose_name_plural = "prendas del pedido"
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["pedido", "variante", "color"], name="una_linea_por_prenda"),
        ]

    def __str__(self):
        return f"{self.cantidad} × {self.variante}"

    @property
    def importe(self):
        return self.precio * self.cantidad


class Pago(models.Model):
    """Plata que entró o que se devolvió. No se edita ni se borra: una devolución es otro renglón."""

    COBRO, DEVOLUCION = "cobro", "devolucion"
    TIPOS = [(COBRO, "Cobro"), (DEVOLUCION, "Devolución")]

    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="pagos")
    tipo = models.CharField(max_length=10, choices=TIPOS, default=COBRO)
    forma = models.CharField(max_length=14, choices=FORMAS_PAGO)
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[validar_monto_positivo])
    fecha = models.DateField(default=timezone.localdate)
    quien = models.CharField("quién", max_length=100, blank=True)

    class Meta:
        verbose_name = "pago"
        verbose_name_plural = "pagos"
        ordering = ["fecha", "pk"]

    def __str__(self):
        return f"{self.get_tipo_display()} de {en_pesos(self.monto)} · {self.pedido.codigo}"

    def clean(self):
        if self.fecha and self.fecha > timezone.localdate():
            raise ValidationError({"fecha": "La fecha no puede ser futura."})


class Opinion(models.Model):
    """La opinión de alguien que compró, con cómo le quedó el talle. Se publica cuando la aprueba el Dueño."""

    CHICO, JUSTO, GRANDE = "chico", "justo", "grande"
    CALCES = [(CHICO, "Me quedó chico"), (JUSTO, "Me quedó como esperaba"), (GRANDE, "Me quedó grande")]
    PUNTAJES = [(5, "5 · Excelente"), (4, "4 · Muy buena"), (3, "3 · Buena"), (2, "2 · Regular"), (1, "1 · Mala")]

    item = models.OneToOneField(ItemPedido, on_delete=models.CASCADE, related_name="opinion")
    producto = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="opiniones", editable=False)
    puntaje = models.PositiveSmallIntegerField("¿qué te pareció?", choices=PUNTAJES)
    calce = models.CharField("¿cómo te quedó el talle?", max_length=8, choices=CALCES)
    texto = models.CharField("contanos (opcional)", max_length=300, blank=True)
    publicada = models.BooleanField(default=False)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "opinión"
        verbose_name_plural = "opiniones"
        ordering = ["-creada"]

    def __str__(self):
        return f"{self.puntaje}/5 para {self.producto.name}"

    def clean(self):
        self.texto = una_linea(self.texto)
        if self.item_id:
            self.producto_id = self.item.variante.product_id
            if self.item.pedido.estado != Pedido.ENTREGADO:
                raise ValidationError("Se puede opinar cuando el pedido ya se entregó.")

    @property
    def autor(self):
        """Solo el primer nombre: es público."""
        return self.item.pedido.nombre.split()[0]


class AvisoStock(models.Model):
    """Alguien quiere que le avisen cuando vuelva un talle agotado."""

    variante = models.ForeignKey(Variante, on_delete=models.CASCADE, related_name="avisos")
    nombre = models.CharField(max_length=60)
    telefono = models.CharField("WhatsApp", max_length=30, validators=[validar_telefono])
    creado = models.DateTimeField(auto_now_add=True)
    avisado = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "aviso de stock"
        verbose_name_plural = "avisos de stock"
        ordering = ["creado"]
        constraints = [
            models.UniqueConstraint(fields=["variante", "telefono"], condition=Q(avisado__isnull=True),
                                    name="un_aviso_pendiente_por_telefono"),
        ]

    def __str__(self):
        return f"{self.nombre} espera {self.variante}"

    def clean(self):
        self.nombre = una_linea(self.nombre)
        if not self.nombre:
            raise ValidationError({"nombre": "Escribí tu nombre."})


class Arrepentimiento(models.Model):
    """El «botón de arrepentimiento» de las compras por internet. No pide cuenta y devuelve un código."""

    codigo = models.CharField("código", max_length=12, unique=True, default=codigo_arrepentimiento, editable=False)
    pedido_codigo = models.CharField("código del pedido", max_length=12, help_text="Empieza con JPX-.")
    nombre = models.CharField("nombre y apellido", max_length=100)
    telefono = models.CharField("teléfono", max_length=30, validators=[validar_telefono])
    motivo = models.CharField("motivo (opcional)", max_length=200, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    resuelto = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "arrepentimiento"
        verbose_name_plural = "arrepentimientos"
        ordering = ["creado"]

    def __str__(self):
        return f"{self.codigo} por {self.pedido_codigo}"

    def clean(self):
        self.pedido_codigo = (self.pedido_codigo or "").strip().upper()
        self.nombre = una_linea(self.nombre)
        if not self.nombre:
            raise ValidationError({"nombre": "Escribí tu nombre."})

    @property
    def pedido(self):
        return Pedido.objects.filter(codigo=self.pedido_codigo).first()
