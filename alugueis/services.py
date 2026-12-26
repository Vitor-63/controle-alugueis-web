import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .models import Cobranca, Contrato

DUAS_CASAS = Decimal("0.01")
ZERO = Decimal("0.00")
CEM = Decimal("100")
DIAS_MES_COMERCIAL = Decimal("30")


def _arredondar(valor):
    return valor.quantize(DUAS_CASAS, ROUND_HALF_UP)


def calcular_data_vencimento(ano, mes, dia_vencimento):
    """Ajusta dias 29–31 para o último dia válido em meses mais curtos."""
    ultimo_dia_mes = calendar.monthrange(ano, mes)[1]
    return date(ano, mes, min(dia_vencimento, ultimo_dia_mes))


def gerar_cobrancas(ano, mes, proprietario=None):
    """Pode rodar várias vezes: não duplica cobranças."""
    competencia = date(ano, mes, 1)
    criadas = 0
    contratos = Contrato.objects.filter(ativo=True)
    if proprietario is not None:
        contratos = contratos.filter(imovel__proprietario=proprietario)
    for c in contratos:
        vencimento = calcular_data_vencimento(ano, mes, c.dia_vencimento)
        if not c.inicio <= vencimento <= c.fim:
            continue
        _, nova = Cobranca.objects.get_or_create(
            contrato=c,
            competencia=competencia,
            defaults={"vencimento": vencimento, "valor": c.valor},
        )
        criadas += nova
    return criadas


def _pagamentos_efetivos_ate(cobranca, hoje):
    """Compensa estornos em LIFO para preservar a data real dos pagamentos válidos."""
    pilha = []
    for lancamento in cobranca.pagamento_set.filter(data__lte=hoje).order_by("data", "pk"):
        valor = Decimal(lancamento.valor)
        if valor > 0:
            pilha.append([lancamento.data, valor])
            continue
        if valor == 0:
            continue
        restante_estorno = -valor
        while restante_estorno > 0 and pilha:
            ultimo = pilha[-1]
            if ultimo[1] <= restante_estorno:
                restante_estorno -= ultimo[1]
                pilha.pop()
            else:
                ultimo[1] -= restante_estorno
                restante_estorno = ZERO
    return [(data, valor) for data, valor in pilha]


def calcular_atraso(cobranca, hoje):
    """Calcula multa única, juros simples pro-rata (mês de 30 dias) e saldo até `hoje`."""
    pagamentos = _pagamentos_efetivos_ate(cobranca, hoje)
    total_pago = sum((valor for _, valor in pagamentos), ZERO)
    pago_no_prazo = sum(
        (valor for data, valor in pagamentos if data <= cobranca.vencimento), ZERO
    )
    principal_em_aberto = max(cobranca.valor - total_pago, ZERO)
    base_vencida = max(cobranca.valor - pago_no_prazo, ZERO)

    if hoje <= cobranca.vencimento or base_vencida == ZERO:
        return {
            "dias": 0,
            "saldo": principal_em_aberto,
            "multa": ZERO,
            "juros": ZERO,
            "total": principal_em_aberto,
        }

    contrato = cobranca.contrato
    multa_bruta = base_vencida * contrato.multa_pct / CEM

    juros_bruto = ZERO
    principal_corrente = base_vencida
    cursor = cobranca.vencimento
    data_quitacao_principal = None

    for data_pag, valor_pag in pagamentos:
        if data_pag <= cobranca.vencimento or principal_corrente == ZERO:
            continue
        dias_periodo = (data_pag - cursor).days
        if dias_periodo > 0:
            juros_bruto += (
                principal_corrente
                * contrato.juros_mes_pct
                / CEM
                * Decimal(dias_periodo)
                / DIAS_MES_COMERCIAL
            )
            cursor = data_pag
        principal_corrente = max(principal_corrente - valor_pag, ZERO)
        if principal_corrente == ZERO:
            data_quitacao_principal = data_pag

    if principal_corrente > ZERO:
        dias_finais = (hoje - cursor).days
        if dias_finais > 0:
            juros_bruto += (
                principal_corrente
                * contrato.juros_mes_pct
                / CEM
                * Decimal(dias_finais)
                / DIAS_MES_COMERCIAL
            )

    multa = _arredondar(multa_bruta)
    juros = _arredondar(juros_bruto)

    # Qualquer valor pago além do principal da cobrança abate primeiro multa e depois juros.
    excedente_pago = max(total_pago - cobranca.valor, ZERO)
    abatimento_multa = min(multa, excedente_pago)
    multa_devida = multa - abatimento_multa
    excedente_restante = excedente_pago - abatimento_multa
    abatimento_juros = min(juros, excedente_restante)
    juros_devidos = juros - abatimento_juros

    total = _arredondar(principal_em_aberto + multa_devida + juros_devidos)
    if total == ZERO:
        dias = 0
    elif principal_em_aberto == ZERO and data_quitacao_principal is not None:
        dias = max((data_quitacao_principal - cobranca.vencimento).days, 0)
    else:
        dias = max((hoje - cobranca.vencimento).days, 0)

    return {
        "dias": dias,
        "saldo": principal_em_aberto,
        "multa": multa_devida,
        "juros": juros_devidos,
        "total": total,
    }
