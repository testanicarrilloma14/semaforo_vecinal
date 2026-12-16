"""python manage.py sembrar_tematicas -> crea las 6 temáticas en Firestore."""
from django.core.management.base import BaseCommand

from tablon.repositorio import obtener_repositorio


class Command(BaseCommand):
    help = "Crea o actualiza las temáticas iniciales en la colección 'tematicas'."

    def handle(self, *args, **options):
        repo = obtener_repositorio()
        repo.sembrar_tematicas()
        for t in repo.listar_tematicas():
            self.stdout.write(f'  {t["icono"]}  {t["nombre"]}  ({t["id"]})')
        self.stdout.write(self.style.SUCCESS("Temáticas listas."))
