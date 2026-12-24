"""
Guardado de archivos privados: las fotos de quienes usan el Lab.

Van a la carpeta privado/, que está fuera de media/ y que ninguna URL publica.
La única forma de verlos es una vista que los entrega a quien hizo la prueba con FileResponse.
"""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class AlmacenamientoPrivado(FileSystemStorage):
    """Igual que el guardado normal de Django, pero en settings.PRIVADO_ROOT.

    La carpeta se lee de settings cada vez que se usa: así los tests la pueden
    cambiar por una temporal y la migración no guarda una ruta de esta máquina.
    """

    @property
    def base_location(self):
        return settings.PRIVADO_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Los archivos privados no tienen dirección pública.")
