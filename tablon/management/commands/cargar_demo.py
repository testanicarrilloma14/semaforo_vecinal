"""python manage.py cargar_demo -> publica unos hilos de ejemplo para enseñar la app."""
from django.core.management.base import BaseCommand

from tablon.demo import cargar_datos_demo


class Command(BaseCommand):
    help = "Crea hilos de ejemplo (útil para la presentación del proyecto)."

    def handle(self, *args, **options):
        n = cargar_datos_demo()
        self.stdout.write(self.style.SUCCESS(f"{n} hilos de ejemplo creados."))
