"""Formularios de prendas y stock (los usa el personal)."""
from django import forms
from django.core.exceptions import ValidationError
from django.utils.text import slugify

from config.formularios import poner_clases

from .models import MovimientoStock, Product, Size


def slug_libre(nombre):
    """El nombre para la dirección web; si ya está usado, le suma un número."""
    base = slugify(nombre)[:44] or "prenda"
    slug, n = base, 2
    while Product.objects.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


class PrendaForm(forms.ModelForm):
    """Alta y edición. En el alta pide también cuántas unidades hay de cada talle."""

    class Meta:
        model = Product
        fields = ["name", "category", "price", "image", "description", "colors", "size_template"]
        labels = {
            "name": "Nombre", "price": "Precio", "image": "Foto", "colors": "Colores",
            "size_template": "Tabla de medidas",
        }
        help_texts = {
            "image": "De frente y con fondo blanco: es la que usa JPEX LAB para probarla.",
            "size_template": "Las medidas de cada talle. Con esto el Lab recomienda el talle.",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "colors": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.campos_talle = {}
        if not self.instance.pk:
            for talle in Size.objects.order_by("pk"):
                nombre = f"talle_{talle.pk}"
                self.campos_talle[nombre] = talle
                self.fields[nombre] = forms.IntegerField(
                    label=f"Talle {talle.name}", min_value=0, max_value=999, required=False,
                    widget=forms.NumberInput(attrs={"placeholder": "No viene"}),
                )
        poner_clases(self)

    def clean(self):
        datos = super().clean()
        if self.campos_talle and all(datos.get(c) is None for c in self.campos_talle):
            if not any(c in self.errors for c in self.campos_talle):
                raise ValidationError("Cargá las unidades de al menos un talle (0 si todavía no llegó).")
        return datos

    def save(self, commit=True):
        if not self.instance.slug:  # después no cambia: los links compartidos siguen andando
            self.instance.slug = slug_libre(self.cleaned_data["name"])
        return super().save(commit)

    def talles_cargados(self):
        """[(Size, unidades)] de los que se completaron."""
        return [(t, self.cleaned_data[c]) for c, t in self.campos_talle.items() if self.cleaned_data.get(c) is not None]


class MoverStockForm(forms.Form):
    """Agregar o quitar unidades de un talle."""

    AGREGAR, QUITAR = "agregar", "quitar"
    MOTIVOS = [m for m in MovimientoStock.MOTIVOS if m[0] in (
        MovimientoStock.INGRESO, MovimientoStock.ROTURA, MovimientoStock.AJUSTE)]

    accion = forms.ChoiceField(choices=[(AGREGAR, "Agregar"), (QUITAR, "Quitar")])
    cantidad = forms.IntegerField(min_value=1, max_value=999)
    motivo = forms.ChoiceField(choices=MOTIVOS)
    nota = forms.CharField(max_length=120, required=False)

    def clean(self):
        datos = super().clean()
        if datos.get("accion") == self.AGREGAR and datos.get("motivo") == MovimientoStock.ROTURA:
            raise ValidationError("Una prenda fallada se quita, no se agrega.")
        if datos.get("accion") == self.QUITAR and datos.get("motivo") == MovimientoStock.INGRESO:
            raise ValidationError("Si llegó mercadería, se agrega. Para quitar elegí fallada o corrección.")
        return datos

    @property
    def cantidad_con_signo(self):
        n = self.cleaned_data["cantidad"]
        return n if self.cleaned_data["accion"] == self.AGREGAR else -n


class AgregarTalleForm(forms.Form):
    talle = forms.ModelChoiceField(Size.objects.none(), empty_label="Elegí un talle")

    def __init__(self, *args, producto, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talle"].queryset = Size.objects.exclude(variantes__product=producto).order_by("pk")
        poner_clases(self)
