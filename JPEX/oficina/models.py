"""Modelos de oficina: personal, gastos e historial."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from config.formularios import en_pesos
from config.validaciones import normalizar, una_linea, validar_dni, validar_monto_positivo


class Empleado(models.Model):
    """Una persona que trabaja en la tienda. Puede tener (o no) un usuario para entrar al sistema."""

    DUENIO, RECEPCION, DEPOSITO = "duenio", "recepcion", "deposito"
    PUESTOS = [(DUENIO, "Dueño"), (RECEPCION, "Recepción"), (DEPOSITO, "Depósito")]
    CON_ACCESO = (DUENIO, RECEPCION)

    nombre = models.CharField("nombre y apellido", max_length=100)
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="empleado", editable=False)
    dni = models.CharField("DNI", max_length=8, unique=True, validators=[validar_dni])
    puesto = models.CharField(max_length=12, choices=PUESTOS)
    sueldo = models.DecimalField("sueldo por mes", max_digits=12, decimal_places=2,
                                 validators=[MinValueValidator(0, "El sueldo no puede ser negativo.")],
                                 help_text="El Dueño puede no tener sueldo (0).")
    ingreso = models.DateField("fecha de ingreso", default=timezone.localdate)
    egreso = models.DateField("fecha de egreso", null=True, blank=True, editable=False)
    activo = models.BooleanField(default=True, editable=False)

    class Meta:
        verbose_name = "empleado"
        verbose_name_plural = "empleados"
        ordering = ["nombre"]
        permissions = [("ver_oficina", "Puede ver números, gastos, empleados e historial")]

    def __str__(self):
        return f"{self.nombre} ({self.get_puesto_display()})"

    def clean(self):
        errores = {}
        self.nombre = una_linea(self.nombre)
        if not self.nombre:
            errores["nombre"] = "Escribí el nombre y apellido."
        if self.ingreso and self.ingreso > timezone.localdate():
            errores["ingreso"] = "La fecha de ingreso no puede ser futura."
        if errores:
            raise ValidationError(errores)

    def get_absolute_url(self):
        return reverse("oficina:detalle_empleado", args=[self.pk])

    @property
    def iniciales(self):
        return "".join(p[0] for p in self.nombre.split()[:2]).upper()


class CategoriaGasto(models.Model):
    nombre = models.CharField(max_length=40, unique=True)

    class Meta:
        verbose_name = "categoría de gasto"
        verbose_name_plural = "categorías de gasto"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    def clean(self):
        """Rechaza repetidas sin mirar mayúsculas ni acentos: Envios = Envíos."""
        self.nombre = una_linea(self.nombre)
        if not self.nombre:
            raise ValidationError({"nombre": "Escribí el nombre de la categoría."})
        for otra in CategoriaGasto.objects.exclude(pk=self.pk):
            if normalizar(otra.nombre) == normalizar(self.nombre):
                raise ValidationError({"nombre": f"Ya existe la categoría «{otra.nombre}»."})


class Gasto(models.Model):
    """Plata que salió. No se borra: se anula, y queda a la vista."""

    fecha = models.DateField(default=timezone.localdate)
    categoria = models.ForeignKey(CategoriaGasto, on_delete=models.PROTECT, related_name="gastos", verbose_name="categoría")
    detalle = models.CharField(max_length=120, blank=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[validar_monto_positivo])
    anulado = models.BooleanField(default=False, editable=False)

    class Meta:
        verbose_name = "gasto"
        verbose_name_plural = "gastos"
        ordering = ["-fecha", "-pk"]

    def __str__(self):
        return f"{en_pesos(self.monto)} en {self.categoria.nombre}"

    def clean(self):
        self.detalle = una_linea(self.detalle)
        if self.fecha and self.fecha > timezone.localdate():
            raise ValidationError({"fecha": "La fecha no puede ser futura. Poné hoy o un día anterior."})


class RegistroCambio(models.Model):
    """Una línea del historial: quién cargó, cambió o eliminó algo, y cuándo."""

    ALTA, CAMBIO, BORRADO = "alta", "cambio", "borrado"
    ACCIONES = [(ALTA, "Cargó"), (CAMBIO, "Cambió"), (BORRADO, "Eliminó")]

    fecha = models.DateTimeField(auto_now_add=True)
    quien = models.CharField("quién", max_length=100)  # queda escrito aunque se borre el usuario
    accion = models.CharField("qué hizo", max_length=10, choices=ACCIONES)
    objeto = models.CharField("con qué", max_length=200)

    class Meta:
        verbose_name = "registro del historial"
        verbose_name_plural = "historial"
        ordering = ["-fecha", "-pk"]
        indexes = [models.Index(fields=["fecha"], name="historial_por_fecha")]

    def __str__(self):
        return f"{self.quien} {self.get_accion_display().lower()} {self.objeto}"
