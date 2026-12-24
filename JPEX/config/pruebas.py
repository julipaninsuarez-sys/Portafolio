"""Ayudas para los tests: datos mínimos y una carpeta temporal para los archivos."""
import io
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from products import stock
from products.models import Category, MovimientoStock, Product, Size


def foto(nombre="foto.png", lado=300, formato="PNG"):
    salida = io.BytesIO()
    Image.new("RGB", (lado, lado), "white").save(salida, formato)
    return SimpleUploadedFile(nombre, salida.getvalue(), content_type="image/png")


class TiendaTestCase(TestCase):
    """Una categoría, talles S y M, y una remera con 5 unidades en M y 0 en S."""

    def setUp(self):
        cache.clear()
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        ajustes = override_settings(MEDIA_ROOT=Path(carpeta) / "media", PRIVADO_ROOT=Path(carpeta) / "privado",
                                    LAB_IA_ACTIVA=False)
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        self.categoria = Category.objects.create(name="Remeras", slug="remeras")
        self.s, self.m = Size.objects.create(name="S"), Size.objects.create(name="M")
        self.remera = Product.objects.create(name="Remera Tool", slug="remera-tool", category=self.categoria, price=10000)
        self.en_s = stock.agregar_talle(self.remera, self.s)
        self.en_m = stock.agregar_talle(self.remera, self.m)
        stock.mover(self.en_m, 5, MovimientoStock.INGRESO)

    def usuario(self, grupo):
        u = User.objects.create_user(grupo.lower(), password="clave-larga-1")
        u.groups.add(Group.objects.get(name=grupo))
        return u

    def entrar(self, grupo="Recepción"):
        u = self.usuario(grupo)
        self.client.force_login(u)
        return u
