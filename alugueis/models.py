from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from .validators import (
    limpar_cpf,
    validar_cpf,
    validar_juros_mes_pct,
    validar_multa_pct,
    validar_nome,
)

PERCENTUAL_MINIMO = Decimal("0")


class Imovel(models.Model):
    proprietario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="imoveis",
    )
    apelido = models.CharField(max_length=60)
    endereco = models.CharField(max_length=200)

    def __str__(self):
        return self.apelido


class Pessoa(models.Model):
    proprietario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pessoas",
    )
    nome = models.CharField(
        max_length=120,
        validators=[validar_nome],
        help_text="Apenas letras (com acentos), espaços, hífen e apóstrofo.",
    )
    cpf = models.CharField(
        "CPF",
        max_length=11,
        validators=[validar_cpf],
        help_text="Informe com ou sem pontuação (ex.: 000.000.000-00).",
    )
    email = models.EmailField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["proprietario", "cpf"],
                name="cpf_unico_por_proprietario",
            ),
        ]

    def clean(self):
        super().clean()
        if self.cpf:
            self.cpf = limpar_cpf(self.cpf)

    def save(self, *args, **kwargs):
        if self.cpf:
            self.cpf = limpar_cpf(self.cpf)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome


class Contrato(models.Model):
    class Garantia(models.TextChoices):
        NENHUMA = "nenhuma", "Sem garantia"
        CAUCAO = "caucao", "Caução"
        FIADOR = "fiador", "Fiador"
        SEGURO = "seguro", "Seguro-fiança"
        FUNDO = "fundo", "Cessão de cotas de fundo"

    class IndiceReajuste(models.TextChoices):
        IPCA = "IPCA", "IPCA (IBGE - inflação oficial)"
        IGPM = "IGP-M", "IGP-M (FGV - índice geral de preços)"
        INPC = "INPC", "INPC (IBGE - famílias de menor renda)"
        IVAR = "IVAR", "IVAR (FGV - variação de aluguéis residenciais)"
        NENHUM = "nenhum", "Sem reajuste"

    imovel = models.ForeignKey(Imovel, on_delete=models.PROTECT)
    inquilino = models.ForeignKey(Pessoa, on_delete=models.PROTECT)
    inicio = models.DateField()
    fim = models.DateField()
    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(PERCENTUAL_MINIMO)],
    )
    dia_vencimento = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(31)],
        help_text=(
            "Dia do mês limite para pagamento (1 a 31). "
            "Em meses mais curtos, usa-se o último dia do mês."
        ),
    )
    indice_reajuste = models.CharField(
        max_length=20,
        choices=IndiceReajuste,
        default=IndiceReajuste.IPCA,
        help_text=(
            "Índice usado no aniversário anual do contrato para corrigir "
            "o valor do aluguel pela inflação."
        ),
    )
    multa_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[validar_multa_pct],
        help_text="Percentual único de multa por atraso (não negativo, respeitando o teto configurado).",
    )
    juros_mes_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[validar_juros_mes_pct],
        help_text="Percentual de juros simples ao mês por atraso (não negativo, respeitando o teto configurado).",
    )
    garantia = models.CharField(
        max_length=10,
        choices=Garantia,
        default=Garantia.NENHUMA,
    )
    ativo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(fim__gt=F("inicio")),
                                   name="fim_depois_do_inicio"),
            models.UniqueConstraint(fields=["imovel"], condition=Q(ativo=True),
                                    name="um_contrato_ativo_por_imovel"),
        ]

    def clean(self):
        super().clean()
        if (
            self.imovel_id
            and self.inquilino_id
            and self.imovel.proprietario_id != self.inquilino.proprietario_id
        ):
            raise ValidationError(
                "O imóvel e o inquilino devem pertencer à mesma conta."
            )

    def __str__(self):
        return f"{self.imovel} - {self.inquilino}"


class Cobranca(models.Model):
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT)
    competencia = models.DateField(help_text="Primeiro dia do mês")
    vencimento = models.DateField()
    valor = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["contrato", "competencia"], name="uma_cobranca_por_mes")]

    def saldo(self):
        pago = self.pagamento_set.aggregate(t=models.Sum("valor"))["t"] or 0
        return self.valor - pago

    def __str__(self):
        return f"{self.contrato} {self.competencia:%m/%Y}"


class Pagamento(models.Model):
    """Imutável. Para estornar, lance um valor negativo."""
    cobranca = models.ForeignKey(Cobranca, on_delete=models.PROTECT)
    data = models.DateField()
    valor = models.DecimalField(max_digits=10, decimal_places=2)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Pagamento não pode ser alterado.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Pagamento não pode ser apagado.")


class Feedback(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="feedbacks",
    )
    mensagem = models.TextField(max_length=1000)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-criado_em"]

    def __str__(self):
        return f"Feedback de {self.usuario} em {self.criado_em:%d/%m/%Y}"
