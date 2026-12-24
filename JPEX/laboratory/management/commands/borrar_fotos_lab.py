from django.core.management.base import BaseCommand

from laboratory.cuidados import borrar_fotos_viejas


class Command(BaseCommand):
    help = "Borra las fotos de personas de las pruebas viejas del Lab (por defecto, de más de LAB_DIAS_FOTOS días)."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, help="0 borra todas.")

    def handle(self, *args, **opciones):
        self.stdout.write(f"Se borraron las fotos de {borrar_fotos_viejas(opciones['dias'])} prueba(s).")
