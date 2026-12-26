from django.core.management.base import BaseCommand
from django.utils import timezone

from alugueis.services import gerar_cobrancas


class Command(BaseCommand):
    help = "Gera as cobranças do mês atual."

    def handle(self, *args, **options):
        hoje = timezone.localdate()
        total = gerar_cobrancas(hoje.year, hoje.month)
        self.stdout.write(f"{total} cobranca(s) criada(s).")
