from decimal import Decimal

from django import template
from django.utils.formats import number_format

from alugueis.validators import formatar_cpf

register = template.Library()


@register.filter
def brl(valor):
    """Formata valores monetários no padrão brasileiro (ex.: R$ 1.500,50)."""
    if valor is None or valor == "":
        return "R$ 0,00"
    numero = Decimal(valor)
    sinal = "-" if numero < 0 else ""
    formatado = number_format(abs(numero), decimal_pos=2, use_l10n=True, force_grouping=True)
    return f"{sinal}R$ {formatado}"


@register.filter
def percentual(valor):
    if valor is None or valor == "":
        return "0,00%"
    formatado = number_format(Decimal(valor), decimal_pos=2, use_l10n=True, force_grouping=True)
    return f"{formatado}%"


@register.filter
def cpf_formatado(valor):
    return formatar_cpf(valor or "")
