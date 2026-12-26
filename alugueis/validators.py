from django.conf import settings
from django.core.exceptions import ValidationError

from decimal import Decimal

CARACTERES_PERMITIDOS_NOME = frozenset({" ", "-", "'"})
TAMANHO_CPF = 11


def limpar_cpf(cpf):
    """Remove apenas pontuação padrão de CPF, preservando demais caracteres para validação."""
    return cpf.strip().replace(".", "").replace("-", "")


def formatar_cpf(cpf):
    digitos = limpar_cpf(cpf)
    if len(digitos) != TAMANHO_CPF or not digitos.isdigit():
        return cpf
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def validar_cpf(cpf):
    digitos = limpar_cpf(cpf)
    if len(digitos) != TAMANHO_CPF or not digitos.isdigit() or len(set(digitos)) == 1:
        raise ValidationError("CPF inválido.")
    for n in (9, 10):
        soma = sum(int(digitos[i]) * (n + 1 - i) for i in range(n))
        if soma * 10 % 11 % 10 != int(digitos[n]):
            raise ValidationError("CPF inválido.")


def validar_nome(nome):
    """Aceita apenas letras (incluindo acentos), espaço, hífen e apóstrofo."""
    nome_limpo = nome.strip()
    if not nome_limpo or not any(caractere.isalpha() for caractere in nome_limpo):
        raise ValidationError("Nome inválido.")
    for caractere in nome_limpo:
        if not caractere.isalpha() and caractere not in CARACTERES_PERMITIDOS_NOME:
            raise ValidationError(
                "Nome deve conter apenas letras (com acentos), espaços, hífen e apóstrofo."
            )


def validar_multa_pct(valor):
    # Lê o teto em tempo de execução para respeitar alterações de configuração e testes.
    teto = Decimal(str(settings.MULTA_MAX_PCT))
    if valor < 0:
        raise ValidationError("A multa não pode ser negativa.")
    if valor > teto:
        raise ValidationError(f"A multa não pode ultrapassar {teto}%.")


def validar_juros_mes_pct(valor):
    # Lê o teto em tempo de execução para respeitar alterações de configuração e testes.
    teto = Decimal(str(settings.JUROS_MES_MAX_PCT))
    if valor < 0:
        raise ValidationError("Os juros ao mês não podem ser negativos.")
    if valor > teto:
        raise ValidationError(f"Os juros ao mês não podem ultrapassar {teto}%.")
