"""El formulario del Lab: revisa todo lo que llega antes de gastar una prueba de IA."""
from django import forms

from products.models import Product

from .models import TryOnSession

FORMATOS = {"JPEG", "PNG", "WEBP"}
LADO_MINIMO, PIXELES_MAXIMOS = 200, 40_000_000


class LabForm(forms.ModelForm):
    product_id = forms.ModelChoiceField(
        Product.objects.filter(available=True), error_messages={
            "required": "Elegí una prenda.", "invalid_choice": "Esa prenda ya no está disponible. Elegí otra."},
    )
    requested_size = forms.CharField(max_length=10, required=False)
    acepta = forms.BooleanField(error_messages={
        "required": "Para generar la prueba tenés que aceptar que la foto se envíe al servicio de IA."})

    class Meta:
        model = TryOnSession
        fields = ["height_cm", "weight_kg", "preferred_fit", "user_image"]
        error_messages = {
            "height_cm": {"required": "Escribí tu altura en centímetros.", "invalid": "La altura tiene que ser un número."},
            "weight_kg": {"required": "Escribí tu peso en kilos.", "invalid": "El peso tiene que ser un número."},
            "user_image": {"invalid_image": "El archivo no es una foto válida."},
        }

    def clean_user_image(self):
        foto = self.cleaned_data.get("user_image")
        if not foto:
            raise forms.ValidationError("Subí una foto tuya de frente.")
        imagen = getattr(foto, "image", None)
        if imagen is None or imagen.format not in FORMATOS:
            raise forms.ValidationError("La foto tiene que ser JPG, PNG o WEBP.")
        if min(imagen.size) < LADO_MINIMO:
            raise forms.ValidationError("La foto es muy chica. Subí una de al menos 200 píxeles por lado.")
        if imagen.width * imagen.height > PIXELES_MAXIMOS:
            raise forms.ValidationError("La foto es demasiado grande. Subí una de hasta 40 megapíxeles.")
        return foto

    def clean(self):
        """El talle elegido tiene que existir en esa prenda; si no, se usa el ideal."""
        datos = super().clean()
        from .utils import get_product_sizes_data

        if datos.get("product_id"):
            talles = {t["size_name"].upper() for t in get_product_sizes_data(datos["product_id"])}
            if (datos.get("requested_size") or "").upper() not in talles:
                datos["requested_size"] = "auto"
        return datos

    def errores(self):
        return [texto for lista in self.errors.values() for texto in lista]
