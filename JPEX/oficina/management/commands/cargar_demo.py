"""Carga una tienda de ejemplo: prendas con sus fotos y medidas, stock, pedidos, gastos y personal.

Las personas y los números son inventados. Las pruebas del Lab van sin foto.
Uso: python manage.py cargar_demo   (solo sobre una base sin prendas)
"""
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from laboratory.models import TryOnSession
from laboratory.utils import calculate_size_and_prompt
from oficina.models import CategoriaGasto, Empleado, Gasto
from oficina.servicios import sincronizar_acceso
from pedidos import servicios
from pedidos.models import EFECTIVO, TRANSFERENCIA, AvisoStock, Cupon, Opinion, Pago, Pedido
from products import stock
from products.forms import slug_libre
from products.models import Category, Color, MovimientoStock, Product, Size, SizeTemplate, SizeTemplateItem, Variante

FOTOS = Path(settings.BASE_DIR) / "demo_fotos"

# Plantilla: (nombre, tela, corte, {talle: (pecho, largo, hombros, manga)})
PLANTILLAS = {
    "Remeras": ("Remera oversize 24/1", "cotton_heavy", "oversize",
                {"S": (53, 70, 49, 22), "M": (56, 72, 52, 23), "L": (59, 75, 55, 24), "XL": (62, 77, 58, 25)}),
    "Buzos": ("Buzo canguro de frisa", "french_terry", "boxy",
              {"S": (57, 67, 54, 60), "M": (60, 69, 57, 61), "L": (63, 72, 60, 62), "XL": (66, 74, 63, 63)}),
    "Musculosas": ("Musculosa clásica", "cotton_light", "regular",
                   {"S": (50, 69, 40, None), "M": (53, 71, 42, None), "L": (56, 74, 44, None), "XL": (59, 76, 46, None)}),
}

PRENDAS = [  # (nombre, categoría, precio, foto)
    ("Remera Terminator 2", "Remeras", 27900, "terminator"),
    ("Remera Modern Clix", "Remeras", 26900, "charli"),
    ("Remera Evita", "Remeras", 25900, "evitayperon"),
    ("Remera Viejas Locas", "Remeras", 25900, "viejaslocas"),
    ("Remera Scorpions", "Remeras", 26900, "scorpions"),
    ("Remera Rammstein", "Remeras", 27900, "rammstein"),
    ("Remera Indio", "Remeras", 25900, "indio"),
    ("Remera Oktubre", "Remeras", 25900, "oktubre"),
    ("Remera Megadeth Rust in Peace", "Remeras", 27900, "megadeth2"),
    ("Remera Megadeth Symphony", "Remeras", 27900, "megadeth3"),
    ("Remera Tool", "Remeras", 27900, "TOOL"),
    ("Remera Iron Maiden Fear of the Dark", "Remeras", 28900, "ironmaiden2"),
    ("Musculosa Megadeth", "Musculosas", 21900, "musculosa_megadeth"),
    ("Musculosa Oktubre", "Musculosas", 21900, "musculosa_oktubre"),
    ("Buzo PR", "Buzos", 52900, "buzo_PR"),
    ("Buzo Rolling Stones", "Buzos", 54900, "buzo_rollingstones"),
    ("Remera Iron Maiden", "Remeras", 28900, "irom_maiden"),
    ("Remera Metallica", "Remeras", 28900, "metallica_jack"),
    ("Remera Led Zeppelin", "Remeras", 27900, "ledzepppelin"),
    ("Remera Pink Floyd 1973", "Remeras", 28900, "pinkfloyd"),
]

GENTE = [
    ("Martina Sosa", "221 555-0101"), ("Tomás Ferreyra", "221 555-0102"), ("Lucía Ibarra", "11 5555-0103"),
    ("Nicolás Vera", "221 555-0104"), ("Camila Duarte", "351 555-0105"), ("Bruno Acosta", "221 555-0106"),
    ("Sofía Luna", "11 5555-0107"), ("Joaquín Ríos", "223 555-0108"),
]
OPINIONES = [
    (5, Opinion.JUSTO, "Tremenda tela, y el talle que me dio el Lab fue exacto."), (4, Opinion.GRANDE, "Muy buena. Me quedó más suelta de lo que esperaba."),
    (5, Opinion.JUSTO, "La estampa se ve igual que en la foto."), (5, Opinion.JUSTO, "Ya la lavé varias veces y sigue impecable."),
    (3, Opinion.CHICO, "Linda, pero la próxima pido un talle más."), (5, Opinion.JUSTO, ""),
]


class Command(BaseCommand):
    help = "Carga datos de ejemplo en una base vacía."

    @transaction.atomic
    def handle(self, *args, **opciones):
        if Product.objects.exists():
            raise CommandError("Ya hay prendas cargadas. Los datos de ejemplo van solo en una base vacía.")
        self.azar = random.Random(7)  # siempre los mismos datos
        self.hoy = timezone.localdate()
        self.personal()
        self.prendas()
        self.ventas_pasadas()
        self.lo_de_hoy()
        self.gastos()
        self.laboratorio()
        self.stdout.write(self.style.SUCCESS(
            f"Listo: {Product.objects.count()} prendas, {Pedido.objects.count()} pedidos y {TryOnSession.objects.count()} pruebas del Lab."))

    def personal(self):
        datos = [("Valentina Roldán", "30111222", Empleado.DUENIO, 0, "duenio"),
                 ("Mateo Giménez", "38222333", Empleado.RECEPCION, 780000, "recepcion"),
                 ("Agustina Paz", "40333444", Empleado.DEPOSITO, 690000, None)]
        for nombre, dni, puesto, sueldo, usuario in datos:
            empleado = Empleado(nombre=nombre, dni=dni, puesto=puesto, sueldo=sueldo, ingreso=self.hoy - timedelta(days=400))
            empleado.full_clean()
            if usuario and settings.DEMO_CLAVE and settings.DEBUG:
                empleado.usuario = User.objects.create_user(usuario, password=settings.DEMO_CLAVE)
            empleado.save()
            sincronizar_acceso(empleado)

    def prendas(self):
        negro = Color.objects.create(name="Negro", hex_code="#000000")
        talles = {n: Size.objects.create(name=n) for n in ("S", "M", "L", "XL")}
        categorias, plantillas = {}, {}
        for nombre, (titulo, tela, corte, medidas) in PLANTILLAS.items():
            categorias[nombre] = Category.objects.create(name=nombre, slug=nombre.lower())
            plantillas[nombre] = tpl = SizeTemplate.objects.create(name=titulo, fabric_type=tela, fit_style=corte)
            for talle, (pecho, largo, hombros, manga) in medidas.items():
                SizeTemplateItem.objects.create(template=tpl, size=talles[talle], chest_width_cm=pecho,
                                                total_length_cm=largo, shoulder_width_cm=hombros, sleeve_length_cm=manga)
        for nombre, categoria, precio, foto in PRENDAS:
            prenda = Product(name=nombre, slug=slug_libre(nombre), category=categorias[categoria], price=precio,
                             size_template=plantillas[categoria], description="Estampa en serigrafía sobre algodón. Se lava del revés y con agua fría.")
            with open(FOTOS / f"{foto}.webp", "rb") as archivo:
                prenda.image.save(f"{foto}.webp", File(archivo), save=False)
            prenda.full_clean()
            prenda.save()
            prenda.colors.add(negro)
            for talle in talles.values():
                stock.mover(stock.agregar_talle(prenda, talle), self.azar.randint(9, 16), MovimientoStock.INGRESO, "Agustina Paz", "Carga inicial")

    def _pedido(self, persona, lineas, forma, **mas):
        nombre, telefono = persona
        probadas = mas.pop("probadas", ())
        return servicios.crear_pedido(Pedido(nombre=nombre, telefono=telefono, forma_pago=forma, **mas), lineas, probadas)

    def _lineas(self, cuantas):
        elegidas = self.azar.sample(list(Variante.objects.select_related("product", "size").filter(stock__gt=3)), cuantas)
        return [(v, "Negro", 1) for v in elegidas]

    def ventas_pasadas(self):
        """Tres meses de ventas ya entregadas, con algunas opiniones."""
        opiniones = iter(OPINIONES)
        for n in range(42):
            dia = self.hoy - timedelta(days=88 - n * 2)
            lineas = self._lineas(self.azar.choice([1, 1, 2, 3]))
            forma = self.azar.choice([TRANSFERENCIA, TRANSFERENCIA, EFECTIVO])
            if n % 4 == 3:
                pedido = servicios.vender_en_mostrador(lineas, forma, quien="Mateo Giménez")
            else:
                probadas = [lineas[0][0].product_id] if n % 2 == 0 else ()
                pedido = self._pedido(self.azar.choice(GENTE), lineas, forma, probadas=probadas)
                pedido = servicios.confirmar(pedido, "Mateo Giménez")
                servicios.cobrar(pedido, forma, "Mateo Giménez")
                pedido = servicios.entregar(pedido)
                if n % 5 == 0 and (dato := next(opiniones, None)):
                    self._opinar(pedido.items.first(), dato)
            momento = timezone.make_aware(datetime(dia.year, dia.month, dia.day, 11, 30))
            Pedido.objects.filter(pk=pedido.pk).update(creado=momento)
            Pago.objects.filter(pedido=pedido).update(fecha=dia)
            MovimientoStock.objects.filter(nota=pedido.codigo).update(creado=momento)
        # Una prenda con varias opiniones, para que se vea el resumen del talle
        destacada = Product.objects.get(name="Remera Pink Floyd 1973")
        for persona, dato in zip(GENTE, OPINIONES[:4]):
            v = destacada.variantes.filter(stock__gt=1).order_by("-stock").first()
            pedido = servicios.confirmar(self._pedido(persona, [(v, "Negro", 1)], TRANSFERENCIA, probadas=[destacada.pk]))
            servicios.cobrar(pedido, TRANSFERENCIA, "Mateo Giménez")
            self._opinar(servicios.entregar(pedido).items.first(), dato)

    def _opinar(self, item, dato):
        puntaje, calce, texto = dato
        opinion = Opinion(item=item, puntaje=puntaje, calce=calce, texto=texto, publicada=True)
        opinion.full_clean()
        opinion.save()

    def lo_de_hoy(self):
        """Un pedido en cada etapa, un talle agotado que alguien espera y un cupón."""
        Cupon.objects.create(codigo="RECITAL20", porcentaje=20, desde=self.hoy, hasta=self.hoy + timedelta(days=30), usos_maximos=50)
        self._pedido(GENTE[0], self._lineas(2), TRANSFERENCIA, entrega=Pedido.ENVIO, direccion="Calle 50 N.º 742, La Plata")
        self._pedido(GENTE[1], self._lineas(1), EFECTIVO, nota="Paso a buscarla después de las 18.")
        servicios.confirmar(self._pedido(GENTE[2], self._lineas(1), TRANSFERENCIA), "Mateo Giménez")
        pago = servicios.confirmar(self._pedido(GENTE[3], self._lineas(2), TRANSFERENCIA), "Mateo Giménez")
        servicios.cobrar(pago, TRANSFERENCIA, "Mateo Giménez")
        servicios.marcar_listo(pago)
        metallica = Product.objects.get(name="Remera Metallica")
        for talle, quedan in (("L", 0), ("M", 1)):
            v = metallica.variantes.get(size__name=talle)
            stock.mover(v, quedan - v.stock, MovimientoStock.AJUSTE, "Agustina Paz", "Conteo del depósito")
        agotada = metallica.variantes.get(size__name="L")
        for nombre, telefono in GENTE[4:7]:
            AvisoStock.objects.create(variante=agotada, nombre=nombre.split()[0], telefono=telefono)
        volvio = Product.objects.get(name="Buzo Rolling Stones").variantes.get(size__name="M")
        AvisoStock.objects.create(variante=volvio, nombre="Joaquín", telefono=GENTE[7][1])

    def gastos(self):
        for categoria, base, cada, detalle in (
            ("Mercadería", 165000, 30, "Remeras lisas y estampado"), ("Envíos", 24000, 15, "Correo"),
            ("Alquiler", 210000, 30, "Local"), ("Publicidad", 38000, 30, "Redes")):
            objeto = CategoriaGasto.objects.create(nombre=categoria)
            for dias in range(3, 88, cada):
                Gasto.objects.create(categoria=objeto, fecha=self.hoy - timedelta(days=dias), detalle=detalle,
                                     monto=Decimal(base + self.azar.randint(0, 12) * 1000))

    def laboratorio(self):
        """Pruebas del Lab sin fotos de nadie: solo medidas, para los números del Dueño."""
        prendas = list(Product.objects.order_by("-pk")[:9])
        for n in range(60):
            prenda = self.azar.choice(prendas[: self.azar.randint(2, 9)])
            altura = self.azar.randint(160, 192)
            peso = round((altura - 100) * self.azar.uniform(0.85, 1.15))
            calce = self.azar.choice(["oversize", "oversize", "regular", "ajustado"])
            talle, texto, prompt, _ = calculate_size_and_prompt(prenda, altura, peso, calce)
            prueba = TryOnSession.objects.create(product=prenda, height_cm=altura, weight_kg=peso, preferred_fit=calce,
                                                 recommended_size=talle, fit_explanation=texto, ai_prompt=prompt)
            TryOnSession.objects.filter(pk=prueba.pk).update(created_at=timezone.now() - timedelta(days=n % 85))
