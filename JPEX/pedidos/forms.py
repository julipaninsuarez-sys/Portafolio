"""Formularios de pedidos. Las reglas viven en el modelo y en servicios.py."""
from django import forms
from django.core.exceptions import ValidationError

from config.formularios import poner_clases
from products.models import Variante

from . import servicios
from .models import FORMAS_PAGO, Arrepentimiento, AvisoStock, Opinion, Pedido


class SinRobots(forms.Form):
    """Un campo escondido que una persona nunca ve. Si viene completo, lo llenó un robot."""

    web = forms.CharField(required=False, label="No completar", widget=forms.TextInput(
        attrs={"tabindex": "-1", "autocomplete": "off"}))

    def clean_web(self):
        if self.cleaned_data["web"]:
            raise ValidationError("No pudimos enviar el formulario.")
        return ""


class PedidoForm(SinRobots, forms.ModelForm):
    """Los datos de quien compra. El carrito viene aparte, en JSON."""

    carrito = forms.CharField(widget=forms.HiddenInput, required=False)
    codigo_cupon = forms.CharField(label="Cupón de descuento (opcional)", max_length=20, required=False)

    class Meta:
        model = Pedido
        fields = ["nombre", "telefono", "entrega", "direccion", "forma_pago", "nota"]
        widgets = {
            "telefono": forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "placeholder": "Ej: 221 555-1234"}),
            "nombre": forms.TextInput(attrs={"autocomplete": "name"}),
            "direccion": forms.TextInput(attrs={"autocomplete": "street-address", "placeholder": "Calle, número y ciudad"}),
        }
        help_texts = {"direccion": "Solo si elegís envío."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["telefono"].required = True
        poner_clases(self)

    def clean_carrito(self):
        lineas = servicios.leer_carrito(self.cleaned_data["carrito"])
        servicios.revisar_stock(lineas)
        return lineas

    def clean_codigo_cupon(self):
        self.instance.cupon = servicios.buscar_cupon(self.cleaned_data["codigo_cupon"])
        return self.cleaned_data["codigo_cupon"]


class AvisoForm(SinRobots, forms.ModelForm):
    class Meta:
        model = AvisoStock
        fields = ["nombre", "telefono"]


class ArrepentimientoForm(SinRobots, forms.ModelForm):
    class Meta:
        model = Arrepentimiento
        fields = ["pedido_codigo", "nombre", "telefono", "motivo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)


class OpinionForm(forms.ModelForm):
    class Meta:
        model = Opinion
        fields = ["puntaje", "calce", "texto"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)


class CobroForm(forms.Form):
    forma = forms.ChoiceField(label="¿Cómo pagó?", choices=FORMAS_PAGO)
    revisado = forms.BooleanField(label="Revisé que la plata entró", error_messages={
        "required": "Antes de registrar el pago, revisá que la plata haya entrado."})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)


class VarianteField(forms.ModelChoiceField):
    def label_from_instance(self, v):
        return f"{v.product.name} · talle {v.size.name} · {'agotado' if not v.stock else f'quedan {v.stock}'}"


def variantes_en_venta():
    return Variante.objects.filter(product__available=True).select_related("product", "size").order_by("product__name", "size_id")


class RenglonForm(forms.Form):
    """Una prenda y cuántas unidades. Se usa en el mostrador y para sumar prendas a un pedido."""

    variante = VarianteField(Variante.objects.none(), label="Prenda", empty_label="Elegí una prenda")
    cantidad = forms.IntegerField(min_value=1, initial=1)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["variante"].queryset = variantes_en_venta()
        poner_clases(self)


class BaseRenglones(forms.BaseFormSet):
    def clean(self):
        if not any(self.errors) and not self.lineas():
            raise ValidationError("Elegí al menos una prenda.")

    def lineas(self):
        """[(variante, "", cantidad)], sumando si la misma prenda está dos veces."""
        suma = {}
        for form in self.forms:
            if form.cleaned_data.get("variante"):
                v = form.cleaned_data["variante"]
                suma[v] = suma.get(v, 0) + form.cleaned_data["cantidad"]
        return [(v, "", n) for v, n in suma.items()]


RenglonesFormSet = forms.formset_factory(RenglonForm, formset=BaseRenglones, extra=1)


class MostradorForm(forms.Form):
    forma = forms.ChoiceField(label="¿Cómo paga?", choices=FORMAS_PAGO)
    nombre = forms.CharField(label="Nombre (opcional)", max_length=100, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        poner_clases(self)
