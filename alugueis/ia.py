import json
import os

from django.utils import timezone

from .models import Cobranca
from .services import calcular_atraso


def dados_anonimos(proprietario=None):
    """Só números: sem nome, CPF, e-mail ou endereço."""
    hoje = timezone.localdate()
    cobrancas = Cobranca.objects.select_related("contrato").order_by("vencimento")
    if proprietario is not None:
        cobrancas = cobrancas.filter(contrato__imovel__proprietario=proprietario)
    itens = []
    for cobranca in cobrancas:
        r = calcular_atraso(cobranca, hoje)
        if r["dias"]:
            itens.append({"contrato": cobranca.contrato_id,
                          "dias_atraso": r["dias"], "total": str(r["total"])})
    return itens


def resumir(itens):
    from anthropic import Anthropic

    resposta = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"]).messages.create(
        model="claude-haiku-5-5",
        max_tokens=1000,
        messages=[{"role": "user", "content":
                   "Priorize estes atrasos de aluguel e sugira o próximo passo "
                   "legal e respeitoso para cada um. Não invente dados. "
                   + json.dumps(itens)}])
    return "".join(b.text for b in resposta.content if b.type == "text")
