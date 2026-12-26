from django.core.management.base import BaseCommand

from alugueis.ia import dados_anonimos, resumir


class Command(BaseCommand):
    help = "Mostra os dados anônimos; com --enviar, pede um resumo à IA."

    def add_arguments(self, parser):
        parser.add_argument("--enviar", action="store_true")

    def handle(self, *args, enviar, **options):
        itens = dados_anonimos()
        if not itens:
            self.stdout.write("Nenhum atraso.")
        elif enviar:
            self.stdout.write(resumir(itens))
        else:
            self.stdout.write(str(itens))
