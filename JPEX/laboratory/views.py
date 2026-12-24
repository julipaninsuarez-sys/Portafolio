from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from products.models import Product

from . import cuidados
from .forms import LabForm
from .models import TryOnSession
from .utils import (
    calculate_size_and_prompt,
    generate_tryon_image,
    get_product_image_info,
    get_product_sizes_data,
)

DATOS_INICIALES = {'height_cm': 175, 'weight_kg': 75, 'preferred_fit': 'oversize'}


@require_GET
def live_search_api(request):
    """
    Buscador Predictivo en Vivo (AJAX / JSON API): recibe ?q=texto y devuelve
    hasta 6 prendas coincidentes en formato JSON sin recargar la página.
    """
    query = request.GET.get('q', '').strip()[:60]
    if len(query) < 2:
        return JsonResponse({'results': []})

    return JsonResponse({'results': [
        {
            'id': prod.id,
            'name': prod.name,
            'price': int(prod.price),
            'image_url': get_product_image_info(prod)[1] or '',
            'detail_url': prod.get_absolute_url(),
            'lab_url': reverse('lab_product', args=[prod.id]),
        }
        for prod in Product.objects.filter(available=True, name__icontains=query)[:6]
    ]})


def _prendas():
    """Las prendas publicadas, con talles y medidas ya traídos (sin consultas N+1)."""
    return Product.objects.filter(available=True).select_related('category', 'size_template').prefetch_related(
        'size_template__items__size', 'detailed_measurements__size', 'measurements',
    )


def _mostrar(request, elegida, datos, requested_size='auto', status=200, **extra):
    """Arma la pantalla del Lab, con o sin resultado."""
    prendas = list(_prendas())
    for prod in prendas:
        prod.resolved_image_url = get_product_image_info(prod)[1]
    if elegida is None and prendas:
        elegida = next((p for p in prendas if p.resolved_image_url), prendas[0])
    return render(request, 'laboratory/lab.html', {
        'products': prendas,
        'selected_product': elegida,
        'selected_garment_url': get_product_image_info(elegida)[1],
        'available_size_names': [t['size_name'] for t in get_product_sizes_data(elegida)],
        'requested_size': requested_size,
        'datos': datos,
        'dias_fotos': settings.LAB_DIAS_FOTOS,
        **extra,
    }, status=status)


def lab_view(request, product_id=None):
    """JPEX LAB. El GET muestra el probador; el POST hace la prueba y redirige al resultado,
    así recargar la página no gasta otra prueba de IA."""
    if request.method != 'POST':
        elegida = get_object_or_404(_prendas(), id=product_id) if product_id else None
        return _mostrar(request, elegida, DATOS_INICIALES, request.GET.get('size', 'auto'))

    form = LabForm(request.POST, request.FILES)
    valido = form.is_valid()
    if not valido or not cuidados.tomar_cupo(request):
        errores = form.errores() if not valido else [
            f'Llegaste al límite de {settings.LAB_PRUEBAS_POR_HORA} pruebas por hora. '
            'La IA es gratuita y compartida: volvé en un rato.']
        return _mostrar(request, form.cleaned_data.get('product_id'), {**DATOS_INICIALES, **request.POST.dict()},
                        request.POST.get('requested_size', 'auto'), 200 if not valido else 429, errores=errores)

    cuidados.limpiar_si_toca()
    prenda = form.cleaned_data['product_id']
    prueba = form.save(commit=False)
    prueba.product = prenda
    prueba.recommended_size, prueba.fit_explanation, prueba.ai_prompt, _ = calculate_size_and_prompt(
        prenda, prueba.height_cm, prueba.weight_kg, prueba.preferred_fit, form.cleaned_data['requested_size'],
    )
    prueba.save()
    cuidados.recordar(request, prueba)

    foto_prenda, _ = get_product_image_info(prenda)
    if foto_prenda:
        resultado = generate_tryon_image(prueba.id, prueba.user_image.path, foto_prenda, prueba.ai_prompt)
        if resultado:
            prueba.result_image = resultado
            prueba.save(update_fields=['result_image'])
    return redirect('lab_resultado', prueba.pk)


def _prueba_propia(request, pk):
    """La prueba, solo para el navegador que la hizo. Para el resto no existe."""
    if not cuidados.es_suya(request, pk):
        raise Http404
    return get_object_or_404(TryOnSession.objects.select_related('product'), pk=pk)


@require_GET
def lab_resultado(request, pk):
    prueba = _prueba_propia(request, pk)
    prenda = prueba.product
    diagnostics = calculate_size_and_prompt(
        prenda, prueba.height_cm, prueba.weight_kg, prueba.preferred_fit, prueba.recommended_size,
    )[3]
    mensaje = (
        f"¡Hola JPEX! Probé la prenda *{prenda.name}* en JPEX LAB. "
        f"Mido {prueba.height_cm} cm, peso {prueba.weight_kg} kg y probé el *Talle {prueba.recommended_size}* "
        f"({prueba.get_preferred_fit_display()}). ¿Tienen stock?"
    )
    datos = {'height_cm': prueba.height_cm, 'weight_kg': prueba.weight_kg, 'preferred_fit': prueba.preferred_fit}
    return _mostrar(
        request, prenda, datos,
        prueba.recommended_size if diagnostics['user_forced_size'] else 'auto',
        session_result=prueba, diagnostics=diagnostics, sin_imagen=not prueba.result_image,
        whatsapp_url=f"https://wa.me/{settings.JPEX_WHATSAPP}?text={quote(mensaje)}",
    )


@require_GET
def lab_foto(request, pk, cual):
    """Entrega la foto de la persona o el resultado, solo a quien hizo la prueba."""
    prueba = _prueba_propia(request, pk)
    foto = {'persona': prueba.user_image, 'resultado': prueba.result_image}.get(cual)
    if not foto or not foto.storage.exists(foto.name):
        raise Http404
    respuesta = FileResponse(foto.open('rb'))
    respuesta['Cache-Control'] = 'private, no-store'
    return respuesta
