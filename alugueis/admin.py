from django.contrib import admin
from django.utils import timezone

from .forms import CobrancaForm, ContratoForm, PagamentoForm, PessoaAdminForm
from .models import Cobranca, Contrato, Feedback, Imovel, Pagamento, Pessoa
from .services import calcular_atraso
from .validators import formatar_cpf


@admin.register(Imovel)
class ImovelAdmin(admin.ModelAdmin):
    list_display = ["apelido", "endereco", "proprietario"]


@admin.register(Pessoa)
class PessoaAdmin(admin.ModelAdmin):
    form = PessoaAdminForm
    list_display = ["nome", "cpf_formatado", "email", "proprietario"]

    @admin.display(description="CPF", ordering="cpf")
    def cpf_formatado(self, obj):
        return formatar_cpf(obj.cpf)


@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    form = ContratoForm
    list_display = [
        "imovel",
        "inquilino",
        "valor",
        "dia_vencimento",
        "indice_reajuste",
        "ativo",
    ]


@admin.register(Cobranca)
class CobrancaAdmin(admin.ModelAdmin):
    form = CobrancaForm
    list_display = [
        "contrato",
        "vencimento",
        "valor",
        "dias_atraso",
        "multa_hoje",
        "juros_hoje",
        "total_hoje",
    ]

    def dias_atraso(self, obj):
        return calcular_atraso(obj, timezone.localdate())["dias"]

    def multa_hoje(self, obj):
        return calcular_atraso(obj, timezone.localdate())["multa"]

    def juros_hoje(self, obj):
        return calcular_atraso(obj, timezone.localdate())["juros"]

    def total_hoje(self, obj):
        return calcular_atraso(obj, timezone.localdate())["total"]


@admin.register(Pagamento)
class PagamentoAdmin(admin.ModelAdmin):
    form = PagamentoForm
    list_display = ["cobranca", "data", "valor"]

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ["usuario", "criado_em", "mensagem"]
    readonly_fields = ["usuario", "criado_em", "mensagem"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
