"""Formularios de oficina. Las reglas de fondo viven en el modelo y en servicios.py."""
from django import forms
from django.contrib.auth.forms import BaseUserCreationForm, SetPasswordForm
from django.core.exceptions import ValidationError
from django.db import transaction

from config.formularios import poner_clases
from pedidos.models import Cupon

from .models import CategoriaGasto, Empleado, Gasto
from .numeros import mes_actual

FECHA = {"widget": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
MAXIMO_DIAS = 366


class RangoForm(forms.Form):
    """El período de Números y Gastos. Sin datos, va del día 1 de este mes a hoy."""

    desde = forms.DateField(required=False, **FECHA)
    hasta = forms.DateField(required=False, **FECHA)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["desde"], self.initial["hasta"] = mes_actual()
        poner_clases(self)

    def clean(self):
        datos = super().clean()
        primero, hoy = mes_actual()
        desde, hasta = datos.get("desde") or primero, datos.get("hasta") or hoy
        if desde > hasta:
            raise ValidationError("La fecha «Desde» no puede ser posterior a «Hasta».")
        if (hasta - desde).days >= MAXIMO_DIAS:
            raise ValidationError("Elegí un período de hasta un año.")
        return {"desde": desde, "hasta": hasta}

    def rango(self):
        """Lo elegido; si no hay nada o está mal, el mes actual."""
        if self.is_bound and self.is_valid():
            return self.cleaned_data["desde"], self.cleaned_data["hasta"]
        return mes_actual()


class EmpleadoForm(forms.ModelForm):
    class Meta:
        model = Empleado
        fields = ["nombre", "dni", "puesto", "sueldo", "ingreso"]
        widgets = {"ingreso": FECHA["widget"]}

    def __init__(self, *args, es_uno_mismo=False, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)
        if es_uno_mismo:
            self.fields["puesto"].disabled = True
            self.fields["puesto"].help_text = "No podés cambiar tu propio puesto."


class AccesoNuevoForm(BaseUserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)


class AccesoClaveForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)


class GastoForm(forms.ModelForm):
    """La categoría se elige o se escribe una nueva ahí mismo."""

    categoria_nueva = forms.CharField(label="O escribí una categoría nueva", max_length=40, required=False)

    class Meta:
        model = Gasto
        fields = ["fecha", "monto", "categoria", "categoria_nueva", "detalle"]
        widgets = {"fecha": FECHA["widget"]}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].required = False
        self.fields["categoria"].empty_label = "Elegí una categoría"
        self.nueva = None
        poner_clases(self)

    def _get_validation_exclusions(self):
        return super()._get_validation_exclusions() | {"categoria"}

    def clean(self):
        datos = super().clean()
        elegida, escrita = datos.get("categoria"), (datos.get("categoria_nueva") or "").strip()
        if bool(elegida) == bool(escrita):
            self.add_error("categoria", "Elegí una categoría o escribí una nueva, pero no las dos.")
        elif escrita:
            self.nueva = CategoriaGasto(nombre=escrita)
            try:
                self.nueva.full_clean()
            except ValidationError as error:
                self.add_error("categoria_nueva", error.messages[0])
        return datos

    @transaction.atomic
    def save(self, commit=True):
        if self.nueva:
            self.nueva.save()
            self.instance.categoria = self.nueva
        return super().save(commit)


class CuponForm(forms.ModelForm):
    class Meta:
        model = Cupon
        fields = ["codigo", "porcentaje", "desde", "hasta", "usos_maximos"]
        widgets = {"desde": FECHA["widget"], "hasta": FECHA["widget"]}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)
