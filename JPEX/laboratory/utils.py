import logging
import os

from django.conf import settings
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

# ==============================================================================
# CONFIGURACIÓN DE PROVEEDORES DE IA
# ==============================================================================
# Tres motores gratuitos de Hugging Face, en cascada: si uno está ocupado se prueba el siguiente.
# HF_TOKEN y LAB_ESPERA_SEGUNDOS están en config/settings.py.


def _llamar(space_id, **parametros):
    """Llama a un Space y espera como mucho LAB_ESPERA_SEGUNDOS, para no dejar a la persona colgada."""
    from gradio_client import Client  # acá adentro: la tienda arranca aunque la IA no esté instalada

    client = Client(space_id, token=settings.HF_TOKEN, verbose=False,
                    download_files=os.path.join(settings.PRIVADO_ROOT, 'laboratory', 'ia'),
                    httpx_kwargs={'timeout': 30})
    tarea = client.submit(**parametros)
    try:
        return tarea.result(timeout=settings.LAB_ESPERA_SEGUNDOS)
    finally:
        tarea.cancel()


def _archivo(path):
    from gradio_client import handle_file

    return handle_file(path)


def _detect_garment_morphology(product, sleeve_length_cm=None):
    """
    Detecta automáticamente si la prenda es una musculosa (sin mangas),
    una remera manga corta o un buzo/campera manga larga según su nombre,
    categoría y medida de manga.
    """
    text_to_check = f"{product.name} {getattr(product.category, 'name', '')}".lower()

    if any(word in text_to_check for word in ['musculosa', 'tank', 'sin manga', 'sleeveless', 'chaleco']):
        return (
            "sleeveless tank top shirt, bare arms, wide armholes, no sleeves",
            "Musculosa (Sin mangas)"
        )

    if any(word in text_to_check for word in ['buzo', 'hoodie', 'canguro', 'crewneck', 'campera', 'sweater', 'frisa']):
        return (
            "long sleeve heavyweight streetwear sweatshirt, ribbed cuffs, thick torso drape",
            "Buzo / Manga Larga"
        )

    if sleeve_length_cm and float(sleeve_length_cm) >= 50:
        return (
            "long sleeve streetwear upper garment",
            "Prenda Manga Larga"
        )

    return (
        "short sleeve graphic streetwear t-shirt, crew neck",
        "Remera Manga Corta"
    )


def _translate_fabric_and_fit(detail_obj, fallback_fit='oversize'):
    """
    Traduce los atributos físicos (tanto de un SizeTemplate como de un ProductMeasurementDetail)
    a instrucciones precisas en inglés para el motor de difusión IDM-VTON.
    """
    fabric_map = {
        'cotton_heavy': ('heavyweight 24/1 structured rigid cotton fabric, structured drape', 'Algodón Pesado 20/1 - 24/1'),
        'cotton_light': ('soft lightweight combed cotton 30/1 fabric, fluid natural drape', 'Algodón Peinado 30/1'),
        'french_terry': ('thick heavyweight french terry fleece fabric, structured volume', 'Frisa / Rústico Pesado'),
        'polyester': ('smooth athletic technical jersey fabric', 'Poliéster / Deportivo'),
        'denim': ('rigid heavy denim workwear texture', 'Jean / Denim'),
    }

    fit_map = {
        'slim': ('slim fitted silhouette, close to torso and chest', 'Slim Fit (Al cuerpo)'),
        'regular': ('classic regular streetwear fit, straight comfortable cut', 'Regular Fit (Clásico)'),
        'oversize': ('oversized streetwear fit, dropped shoulder seams, wide relaxed chest', 'Oversize (Hombros caídos)'),
        'boxy': ('boxy cropped streetwear cut, wide chest and structured squared hem', 'Boxy Fit (Ancho y recto)'),
    }

    stretch_map = {
        'none': 'Rígido (No cede)',
        'low': 'Elasticidad leve (Cede 1-2 cm)',
        'high': 'Elastizado',
    }

    if detail_obj and hasattr(detail_obj, 'fabric_type'):
        fabric_en, fabric_es = fabric_map.get(detail_obj.fabric_type, fabric_map['cotton_heavy'])
        fit_en, fit_es = fit_map.get(detail_obj.fit_style, fit_map['oversize'])
        stretch_es = stretch_map.get(detail_obj.stretch_level, 'Elasticidad leve')
        extra_prompt = (detail_obj.ai_extra_prompt or '').strip()
        return fabric_en, fabric_es, fit_en, fit_es, stretch_es, extra_prompt

    fit_en, fit_es = fit_map.get(fallback_fit, fit_map['oversize'])
    return (
        'heavyweight structured streetwear cotton fabric',
        'Algodón Urbano JPEX',
        fit_en,
        fit_es,
        'Estándar',
        ''
    )


def get_product_sizes_data(product):
    """
    Obtiene las especificaciones de talles de la prenda con BAJO ACOPLAMIENTO:
    1. Delega primero en `product.get_size_specs()`, que resuelve automáticamente
       si el producto usa una Plantilla Reutilizable (`SizeTemplate`) o medidas
       individuales (`ProductMeasurementDetail`).
    2. Mantiene compatibilidad hacia atrás con `ProductMeasurement` o tabla por defecto.
    """
    if not product:
        return []

    # 1. Delegación limpia al método de dominio del modelo Product
    if hasattr(product, 'get_size_specs'):
        specs = product.get_size_specs()
        if specs:
            return specs

    # 2. Compatibilidad con tabla legacy si existiera
    if hasattr(product, 'measurements'):
        legacy_qs = product.measurements.all().order_by('chest_cm')
        if legacy_qs.exists():
            return [
                {
                    'size_name': lm.size,
                    'chest_cm': float(lm.chest_cm),
                    'length_cm': float(lm.length_cm),
                    'shoulder_cm': round(float(lm.chest_cm) * 0.92, 1),
                    'sleeve_cm': None,
                    'hem_cm': None,
                    'detail_obj': None,
                    'fallback_fit': lm.fit_type,
                    'source': 'legacy',
                }
                for lm in legacy_qs
            ]

    # 3. Respaldo por defecto si una prenda fue creada sin plantilla ni medidas
    default_table = [
        ('S', 53.0, 70.0, 49.0),
        ('M', 56.0, 72.0, 52.0),
        ('L', 59.0, 75.0, 55.0),
        ('XL', 62.0, 77.0, 58.0),
    ]
    return [
        {
            'size_name': s_name,
            'chest_cm': chest,
            'length_cm': length,
            'shoulder_cm': shoulder,
            'sleeve_cm': None,
            'hem_cm': None,
            'detail_obj': None,
            'fallback_fit': 'oversize',
            'source': 'default',
        }
        for s_name, chest, length, shoulder in default_table
    ]


def get_product_image_info(product):
    """
    Delega la resolución de imagen al método `product.get_image_info()` del modelo Product,
    manteniendo bajo acoplamiento entre `laboratory` y `products`.
    """
    if not product:
        return None, None
    if hasattr(product, 'get_image_info'):
        return product.get_image_info()
    return None, None


def calculate_size_and_prompt(product, height_cm, weight_kg, preferred_fit, requested_size=None):
    """
    Motor Biométrico V2:
    Evalúa la curva de talles (proveniente de una SizeTemplate o de medidas individuales),
    calcula el talle ideal o simula el talle elegido manualmente por el usuario,
    y construye el prompt morfológico para la IA.
    """
    base_chest_cm = 38.0 + (weight_kg * 0.16) + ((height_cm - 170) * 0.05)

    if preferred_fit == 'ajustado':
        desired_ease_cm = 3.0
    elif preferred_fit == 'regular':
        desired_ease_cm = 6.5
    else:
        desired_ease_cm = 10.5

    target_garment_width = round(base_chest_cm + desired_ease_cm, 1)
    sizes_data = get_product_sizes_data(product)

    ideal_entry = min(sizes_data, key=lambda item: abs(item['chest_cm'] - target_garment_width))
    ideal_size_name = ideal_entry['size_name']

    chosen_entry = ideal_entry
    user_forced_size = False
    if requested_size and requested_size != 'auto':
        for item in sizes_data:
            if item['size_name'].upper() == requested_size.upper():
                chosen_entry = item
                user_forced_size = item is not ideal_entry
                break

    final_size = chosen_entry['size_name']
    garment_width = round(chosen_entry['chest_cm'])
    garment_length = round(chosen_entry['length_cm'])
    garment_shoulder = round(chosen_entry['shoulder_cm']) if chosen_entry['shoulder_cm'] else None
    garment_sleeve = round(chosen_entry['sleeve_cm']) if chosen_entry['sleeve_cm'] else None

    real_diff = round(chosen_entry['chest_cm'] - base_chest_cm, 1)

    if real_diff < 2:
        sensacion_calce = "muy ajustado al cuerpo (al límite de tu contorno de torso)"
        visual_drape_en = "tight skin-tight fit stretched across chest"
        calce_badge = "Muy Ajustado"
    elif real_diff <= 4.5:
        sensacion_calce = "al cuerpo en pecho y hombros (calce Slim)"
        visual_drape_en = "slim fitted cut, snug around chest and shoulders"
        calce_badge = "Al Cuerpo / Slim"
    elif real_diff <= 8.0:
        sensacion_calce = "cómodo, de caída recta y clásica (calce Regular)"
        visual_drape_en = "regular classic fit, natural straight drape on torso"
        calce_badge = "Clásico / Regular"
    elif real_diff <= 12.5:
        sensacion_calce = "holgado, con caída de hombros y estética urbana (Oversize)"
        visual_drape_en = "oversized boxy streetwear fit, dropped shoulders, relaxed wide drape"
        calce_badge = "Oversize Urbano"
    else:
        sensacion_calce = "extra holgado / Mega Oversize con bastante amplitud en torso"
        visual_drape_en = "extra baggy mega-oversized streetwear fit, very wide chest and low dropped shoulders"
        calce_badge = "Extra Holgado"

    garment_type_en, garment_type_es = _detect_garment_morphology(product, garment_sleeve)
    fabric_en, fabric_es, fit_en, fit_es, stretch_es, extra_prompt = _translate_fabric_and_fit(
        chosen_entry.get('detail_obj'),
        chosen_entry.get('fallback_fit', 'oversize')
    )

    size_comparison = []
    for item in sizes_data:
        diff_item = round(item['chest_cm'] - base_chest_cm, 1)
        if diff_item < 2:
            tag = "Muy chico / Ajustado"
        elif diff_item <= 4.5:
            tag = "Al cuerpo (Slim)"
        elif diff_item <= 8.0:
            tag = "Clásico (Regular)"
        elif diff_item <= 12.5:
            tag = "Holgado (Oversize)"
        else:
            tag = "Extra Holgado"

        size_comparison.append({
            'size': item['size_name'],
            'chest_cm': round(item['chest_cm']),
            'length_cm': round(item['length_cm']),
            'shoulder_cm': round(item['shoulder_cm']) if item['shoulder_cm'] else '-',
            'diff_cm': f"+{round(diff_item)}" if diff_item >= 0 else str(round(diff_item)),
            'fit_tag': tag,
            'is_ideal': item['size_name'] == ideal_size_name,
            'is_selected': item['size_name'] == final_size,
        })

    shoulder_text = f", {garment_shoulder} cm de hombros" if garment_shoulder else ""
    if user_forced_size and final_size != ideal_size_name:
        fit_explanation = (
            f"Elegiste probar manualmente el Talle {final_size} ({garment_width} cm de axila a axila, "
            f"{garment_length} cm de largo{shoulder_text}). Para tu contextura ({height_cm} cm y {weight_kg} kg), "
            f"este talle te quedará {sensacion_calce}. "
            f"💡 Nota: Para el calce {preferred_fit} que indicaste, tu talle ideal recomendado por JPEX es el {ideal_size_name}."
        )
    else:
        fit_explanation = (
            f"Para tu contextura ({height_cm} cm y {weight_kg} kg) buscando un calce {preferred_fit}, "
            f"tu talle ideal es el {final_size}. Esta prenda en talle {final_size} mide {garment_width} cm de axila a axila, "
            f"{garment_length} cm de largo{shoulder_text} ({fit_es} en {fabric_es}), por lo que te quedará {sensacion_calce}."
        )

    prompt_parts = [
        f"{product.name}",
        garment_type_en,
        fabric_en,
        visual_drape_en,
        "high resolution centered chest graphic print preserved accurately",
        f"garment chest width {garment_width}cm on {height_cm}cm person",
    ]
    if extra_prompt:
        prompt_parts.append(extra_prompt)

    ai_prompt = ", ".join(prompt_parts)

    diagnostics = {
        'ideal_size': ideal_size_name,
        'selected_size': final_size,
        'user_forced_size': user_forced_size,
        'garment_type_es': garment_type_es,
        'fabric_es': fabric_es,
        'fit_es': fit_es,
        'stretch_es': stretch_es,
        'calce_badge': calce_badge,
        'garment_width': garment_width,
        'garment_length': garment_length,
        'garment_shoulder': garment_shoulder,
        'size_comparison': size_comparison,
    }

    return final_size, fit_explanation, ai_prompt, diagnostics


def prepare_rgb_jpg_for_ai(img_path, temp_name, is_garment=False):
    """
    Preprocesador de Estudio 3:4 (768x1024) para Modelos de Difusión Virtual Try-On.
    """
    temp_dir = os.path.join(settings.PRIVADO_ROOT, 'laboratory', 'temp')
    os.makedirs(temp_dir, exist_ok=True)
    out_path = os.path.join(temp_dir, f"{temp_name}.jpg")

    target_size = (768, 1024)

    with Image.open(img_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img)

        if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
            rgba_img = img.convert('RGBA')
            white_bg = Image.new('RGB', rgba_img.size, (255, 255, 255))
            white_bg.paste(rgba_img, mask=rgba_img.split()[3])
            rgb_img = white_bg
        else:
            rgb_img = img.convert('RGB')

        if is_garment:
            rgb_img.thumbnail((680, 900), Image.Resampling.LANCZOS)
            studio_canvas = Image.new('RGB', target_size, (255, 255, 255))
            offset_x = (target_size[0] - rgb_img.width) // 2
            offset_y = (target_size[1] - rgb_img.height) // 2
            studio_canvas.paste(rgb_img, (offset_x, offset_y))
            final_img = studio_canvas
        else:
            rgb_img.thumbnail((1024, 1365), Image.Resampling.LANCZOS)
            final_img = rgb_img

        final_img.save(out_path, 'JPEG', quality=95)

    return out_path


def _extract_gradio_result_path(result):
    if not result:
        return None
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        return result.get('image') or result.get('path') or result.get('url')
    if isinstance(result, (list, tuple)) and len(result) > 0:
        first_item = result[0]
        if isinstance(first_item, str):
            return first_item
        if isinstance(first_item, dict):
            return first_item.get('image') or first_item.get('path')
        if isinstance(first_item, (list, tuple)) and len(first_item) > 0:
            return _extract_gradio_result_path(first_item[0])
    return None


def _run_idm_vton_space(space_id, clean_user_jpg, clean_garment_jpg, ai_prompt):
    result = _llamar(
        space_id,
        dict={"background": _archivo(clean_user_jpg), "layers": [], "composite": None},
        garm_img=_archivo(clean_garment_jpg),
        garment_des=ai_prompt,
        is_checked=True,
        is_checked_crop=True,
        denoise_steps=35,
        seed=42,
        api_name="/tryon"
    )
    return _extract_gradio_result_path(result)


def _run_ootdiffusion_space(clean_user_jpg, clean_garment_jpg):
    result = _llamar(
        "levihsu/OOTDiffusion",
        vton_img=_archivo(clean_user_jpg),
        garm_img=_archivo(clean_garment_jpg),
        n_samples=1,
        n_steps=25,
        image_scale=2.0,
        seed=42,
        api_name="/process_hd"
    )
    return _extract_gradio_result_path(result)


def generate_tryon_image(session_id, user_img_path, garment_img_path, ai_prompt):
    """
    Router Principal de Generación Virtual Try-On en cascada.
    Devuelve la ruta (relativa a PRIVADO_ROOT) de la imagen, o None si ningún motor respondió.
    El detalle técnico de cada falla queda en el log, no en la pantalla.
    """
    if not settings.LAB_IA_ACTIVA:
        return None

    temporales = []
    try:
        clean_user_jpg = prepare_rgb_jpg_for_ai(user_img_path, f"user_{session_id}", is_garment=False)
        temporales.append(clean_user_jpg)
        clean_garment_jpg = prepare_rgb_jpg_for_ai(garment_img_path, f"garment_{session_id}", is_garment=True)
        temporales.append(clean_garment_jpg)

        free_engines = [
            ("IDM-VTON Principal", lambda: _run_idm_vton_space("yisol/IDM-VTON", clean_user_jpg, clean_garment_jpg, ai_prompt)),
            ("IDM-VTON Mirror", lambda: _run_idm_vton_space("Nymbo/Virtual-Try-On", clean_user_jpg, clean_garment_jpg, ai_prompt)),
            ("OOTDiffusion HD", lambda: _run_ootdiffusion_space(clean_user_jpg, clean_garment_jpg)),
        ]
        for engine_name, engine_runner in free_engines:
            try:
                generado = engine_runner()
                if generado and os.path.exists(generado):
                    temporales.append(generado)
                    return _guardar_resultado(generado, session_id)
                logger.warning("JPEX LAB: %s no devolvió una imagen (prueba %s)", engine_name, session_id)
            except Exception as err:  # un motor ajeno puede fallar de cualquier forma: se sigue con el próximo
                logger.warning("JPEX LAB: %s ocupado o con error (prueba %s): %r", engine_name, session_id, err)
        return None
    except (OSError, ValueError) as err:
        logger.warning("JPEX LAB: no se pudieron preparar las fotos de la prueba %s: %r", session_id, err)
        return None
    finally:
        for archivo in temporales:  # las copias de la foto no quedan dando vueltas
            try:
                os.remove(archivo)
            except OSError:
                pass


def _guardar_resultado(origen, session_id):
    """Abre lo que mandó el motor y lo vuelve a guardar como PNG: si no es una imagen, falla acá."""
    relativa = f"laboratory/results/tryon_session_{session_id}.png"
    destino = os.path.join(settings.PRIVADO_ROOT, relativa)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with Image.open(origen) as imagen:
        imagen.convert('RGB').save(destino, 'PNG')
    return relativa
