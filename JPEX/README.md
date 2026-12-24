# JPEX: una tienda de ropa donde te probás la prenda con IA

![Portada de la tienda](docs/home.jpg)

## El problema y la idea

Comprar ropa por internet tiene dos dudas de siempre: **¿cómo me queda?** y **¿qué talle pido?** Una foto de la prenda sobre fondo blanco no contesta ninguna.

JPEX prueba otra forma de mostrarla. En **JPEX LAB** subís una foto tuya, ponés tu altura y tu peso, y la página:

- genera una imagen tuya con la prenda puesta, usando modelos de IA por API;
- recomienda un talle comparando tus datos con las medidas reales de la prenda.

Alrededor del Lab hay una tienda completa: catálogo, carrito, pedidos, stock y la administración del negocio.

![JPEX LAB](docs/lab.jpg)

## Demo en un paso

Hace falta **Python 3.13 o superior**, y conexión a internet.

- **Windows:** doble clic en `DEMO.bat`
- **Linux o macOS:** `python3 demo.py`

La primera vez instala las dependencias. Después arma una base de ejemplo nueva y abre el navegador. Para entrar como personal, usá el enlace **Personal** al pie de la página:

| Usuario | Clave | Qué ve |
|---|---|---|
| `recepcion` | `demo2026` | El trabajo del día: pedidos, ventas, prendas y stock |
| `duenio` | `demo2026` | Lo mismo, más los números y la administración |

Las personas, los pedidos y los importes de la demo son inventados.

## Qué hace cada uno

**Cliente** (sin cuenta)
- Filtra por talle y color, ordena por precio y guarda favoritos.
- Ve la guía de talles de cada prenda y cómo les quedó a otros: chico, como se espera o grande.
- Se prueba la ropa en el Lab.
- Hace el pedido y lo sigue con un enlace. Si su talle está agotado, pide que le avisen.

**Recepción**
- Agrega y quita prendas, talles y unidades. Cada movimiento de stock queda anotado.
- Confirma, cobra y entrega pedidos. También les agrega o quita prendas mientras no estén pagos.
- Vende en el local, con todas las prendas que haga falta: el límite es el stock.

**Dueño**
- Ve cuánto entró, cuánto salió, qué se vende y **qué aporta el Lab**: cuántas prendas vendidas se habían probado antes.
- Maneja gastos, cupones, opiniones, empleados y el historial de cambios.

| Hoy, la pantalla de trabajo | Números, solo para el Dueño |
|---|---|
| ![Hoy](docs/hoy.jpg) | ![Números](docs/numeros.jpg) |

## Cómo se conecta con la IA

El Lab llama a tres modelos de prueba virtual publicados en Hugging Face: IDM-VTON, Nymbo Virtual Try-On y OOTDiffusion. Si uno no responde, prueba con el siguiente. Si no responde ninguno, la persona igual recibe su talle recomendado y un aviso claro.

**Cuidado de las fotos.** Se pide permiso antes de enviarlas al servicio externo. Solo las ve el navegador que hizo la prueba, y se borran del servidor de JPEX a los 7 días, con la primera prueba que se haga después o con `python manage.py borrar_fotos_lab`.

**Límites.** Los modelos son gratuitos y compartidos: pueden tardar o estar ocupados. La imagen es una aproximación y no reemplaza a la guía de talles. Antes de un uso comercial hay que revisar la licencia de cada modelo.

## Cómo está hecho

Python, Django 5.2, SQLite, Bootstrap 5 y JavaScript sin frameworks.

| App | Qué contiene |
|---|---|
| `products` | Prendas, talles, medidas, stock y catálogo |
| `laboratory` | JPEX LAB: la conexión con la IA y el cálculo del talle |
| `pedidos` | Pedidos, pagos, cupones, opiniones y avisos. Las reglas están en `servicios.py` |
| `oficina` | Números, gastos, empleados, historial y los datos de ejemplo |

Los precios, los descuentos y el stock se controlan siempre en el servidor. Para correr los 80 tests, abrí la demo una vez, copiá `.env.example` como `.env` y usá:

```
.venv\Scripts\python manage.py test        (Windows)
.venv/bin/python manage.py test            (Linux o macOS)
```

Las opciones, como el WhatsApp de la tienda o el token de Hugging Face, están en `.env.example`. La demo no las necesita.

Autor: **Julián Panin Suárez**
