from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.db import models

from .models import Cobranca, Contrato, Feedback, Imovel, Pagamento, Pessoa
from .validators import formatar_cpf, limpar_cpf, validar_cpf


class CadastroUsuarioForm(UserCreationForm):
    email = forms.EmailField(
        label="E-mail (opcional)",
        required=False,
        help_text="Use apenas dados fictícios neste ambiente de testes.",
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def save(self, commit=True):
        usuario = super().save(commit=False)
        # Garante perfil estritamente comum, sem acesso ao painel administrativo Django.
        usuario.is_staff = False
        usuario.is_superuser = False
        usuario.is_active = True
        if commit:
            usuario.save()
        return usuario


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["mensagem"]
        labels = {"mensagem": "Seu feedback"}
        help_texts = {
            "mensagem": "Conte o que achou fácil, o que ficou confuso ou o que gostaria de melhorar."
        }
        widgets = {
            "mensagem": forms.Textarea(
                attrs={"rows": 5, "placeholder": "Escreva sua opinião ou sugestão..."}
            )
        }


class ImovelForm(forms.ModelForm):
    class Meta:
        model = Imovel
        fields = ["apelido", "endereco"]
        labels = {
            "apelido": "Apelido do imóvel",
            "endereco": "Endereço completo",
        }
        help_texts = {
            "apelido": "Nome curto para identificar rapidamente (ex.: Casa 1, Apto 302).",
        }


class PessoaForm(forms.ModelForm):
    # Permite digitar pontuação (14 chars), mas salva sempre 11 dígitos no banco.
    cpf = forms.CharField(
        label="CPF",
        max_length=14,
        help_text="Informe com ou sem pontuação (ex.: 000.000.000-00).",
    )

    class Meta:
        model = Pessoa
        fields = ["nome", "cpf", "email"]

    def __init__(self, *args, proprietario=None, **kwargs):
        self.proprietario = proprietario
        super().__init__(*args, **kwargs)
        if proprietario is not None and not self.instance.pk:
            self.instance.proprietario = proprietario
        if self.instance.pk and self.instance.cpf:
            self.initial["cpf"] = formatar_cpf(self.instance.cpf)

    def clean_cpf(self):
        cpf = self.cleaned_data["cpf"]
        validar_cpf(cpf)
        cpf_limpo = limpar_cpf(cpf)
        # Valida unicidade por proprietário aqui porque `proprietario` não é editável pelo formulário.
        if self.proprietario is not None:
            conflito = Pessoa.objects.filter(
                proprietario=self.proprietario, cpf=cpf_limpo
            )
            if self.instance.pk:
                conflito = conflito.exclude(pk=self.instance.pk)
            if conflito.exists():
                raise ValidationError("Você já cadastrou uma pessoa com este CPF.")
        return cpf_limpo

    def save(self, commit=True):
        instancia = super().save(commit=False)
        if self.proprietario is not None:
            instancia.proprietario = self.proprietario
        if commit:
            instancia.save()
        return instancia


class PessoaAdminForm(PessoaForm):
    class Meta(PessoaForm.Meta):
        fields = ["proprietario", "nome", "cpf", "email"]


class ContratoForm(forms.ModelForm):
    class Meta:
        model = Contrato
        # Ordem mental do usuário: primeiro imóvel, inquilino e vigência; depois valores e regras.
        fields = [
            "imovel",
            "inquilino",
            "inicio",
            "fim",
            "valor",
            "dia_vencimento",
            "indice_reajuste",
            "multa_pct",
            "juros_mes_pct",
            "garantia",
            "ativo",
        ]
        localized_fields = ("valor", "multa_pct", "juros_mes_pct")
        widgets = {
            "inicio": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "fim": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }

    def __init__(self, *args, proprietario=None, **kwargs):
        super().__init__(*args, **kwargs)
        if proprietario is not None:
            # Impede vincular imóvel ou inquilino de outra conta mesmo via POST adulterado.
            self.fields["imovel"].queryset = Imovel.objects.filter(
                proprietario=proprietario
            ).order_by("apelido")
            self.fields["inquilino"].queryset = Pessoa.objects.filter(
                proprietario=proprietario
            ).order_by("nome")

    def clean(self):
        dados = super().clean()
        inicio = dados.get("inicio")
        fim = dados.get("fim")
        if inicio and fim and fim <= inicio:
            self.add_error("fim", "A data de término deve ser posterior à data de início.")
        imovel = dados.get("imovel")
        ativo = dados.get("ativo")
        if imovel and ativo:
            conflito = Contrato.objects.filter(imovel=imovel, ativo=True)
            if self.instance.pk:
                conflito = conflito.exclude(pk=self.instance.pk)
            if conflito.exists():
                self.add_error(
                    "ativo",
                    "Este imóvel já possui outro contrato ativo. Encerre-o antes de ativar um novo.",
                )
        return dados


class CobrancaForm(forms.ModelForm):
    class Meta:
        model = Cobranca
        fields = "__all__"
        localized_fields = ("valor",)


class PagamentoForm(forms.ModelForm):
    class Meta:
        model = Pagamento
        fields = "__all__"
        localized_fields = ("valor",)


class PagamentoLancamentoForm(forms.Form):
    """Formulário amigável que evita digitação manual de sinal negativo para estornos."""

    class TipoLancamento(models.TextChoices):
        PAGAMENTO = "pagamento", "Pagamento recebido"
        ESTORNO = "estorno", "Estorno (cancela valor já pago)"

    tipo = forms.ChoiceField(
        label="Tipo de lançamento",
        choices=TipoLancamento,
        initial=TipoLancamento.PAGAMENTO,
        widget=forms.RadioSelect,
        help_text="Escolha Estorno para reverter um pagamento anterior sem apagar o histórico.",
    )
    cobranca = forms.ModelChoiceField(
        label="Cobrança",
        queryset=Cobranca.objects.none(),
    )
    data = forms.DateField(
        label="Data do lançamento",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    valor = forms.DecimalField(
        label="Valor (sempre positivo)",
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        localize=True,
        help_text="Digite o valor em reais (ex.: 1.500,50). No modo Estorno, o sinal negativo é aplicado automaticamente.",
    )
    confirmar_estorno = forms.BooleanField(
        label="Confirmo que desejo registrar um estorno (este lançamento não pode ser editado nem apagado).",
        required=False,
    )

    def __init__(self, *args, proprietario=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = Cobranca.objects.select_related(
            "contrato__imovel", "contrato__inquilino"
        ).order_by("-vencimento")
        if proprietario is not None:
            queryset = queryset.filter(contrato__imovel__proprietario=proprietario)
        self.fields["cobranca"].queryset = queryset

    def clean(self):
        dados = super().clean()
        if dados.get("tipo") == self.TipoLancamento.ESTORNO and not dados.get("confirmar_estorno"):
            self.add_error(
                "confirmar_estorno",
                "Marque a confirmação para registrar um estorno no histórico imutável.",
            )
        return dados

    def salvar(self):
        if not self.is_valid():
            raise ValidationError("Dados inválidos para registrar o lançamento.")
        valor = self.cleaned_data["valor"]
        if self.cleaned_data["tipo"] == self.TipoLancamento.ESTORNO:
            valor = -abs(valor)
        return Pagamento.objects.create(
            cobranca=self.cleaned_data["cobranca"],
            data=self.cleaned_data["data"],
            valor=valor,
        )
