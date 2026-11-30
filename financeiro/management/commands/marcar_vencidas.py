from django.core.management.base import BaseCommand

from financeiro.servicos import marcar_vencidas_de_todos


class Command(BaseCommand):
    help = "Marca como VENCIDO toda mensalidade PENDENTE cujo vencimento já passou (US-30346)."

    def handle(self, *args, **options):
        total = marcar_vencidas_de_todos()
        self.stdout.write(self.style.SUCCESS(f"{total} mensalidade(s) marcada(s) como vencida(s)."))
