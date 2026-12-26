from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils.formats import number_format

from .forms import CobrancaForm, ContratoForm, PagamentoForm, PessoaForm
from .models import Cobranca, Contrato, Imovel, Pagamento, Pessoa
from .services import calcular_atraso, gerar_cobrancas
from .validators import formatar_cpf, validar_nome


class CobrancaTests(TestCase):
    def setUp(self):
        self.dono = get_user_model().objects.create_user(
            username="dono_cobranca", password="SenhaForteTeste!123"
        )
        self.imovel = Imovel.objects.create(
            proprietario=self.dono, apelido="Casa 1", endereco="Rua Teste"
        )
        self.inquilino = Pessoa.objects.create(
            proprietario=self.dono, nome="Fictício", cpf="52998224725"
        )
        self.contrato = Contrato.objects.create(
            imovel=self.imovel,
            inquilino=self.inquilino,
            inicio=date(2027, 1, 1),
            fim=date(2029, 7, 1),
            valor=Decimal("1000"),
            dia_vencimento=10,
            multa_pct=Decimal("10"),
            juros_mes_pct=Decimal("1"),
        )
        gerar_cobrancas(2027, 1)
        self.cobranca = Cobranca.objects.get()

    def pagar(self, valor, data=date(2027, 1, 10)):
        return Pagamento.objects.create(
            cobranca=self.cobranca, data=data, valor=Decimal(valor)
        )

    def test_nao_duplica(self):
        self.assertEqual(gerar_cobrancas(2027, 1), 0)

    def test_no_vencimento_nao_ha_atraso(self):
        r = calcular_atraso(self.cobranca, date(2027, 1, 10))
        self.assertEqual((r["dias"], r["multa"], r["juros"]), (0, 0, 0))

    def test_pagamento_parcial(self):
        self.pagar("400")
        r = calcular_atraso(self.cobranca, date(2027, 2, 9))
        self.assertEqual(
            (r["dias"], r["saldo"], r["multa"], r["juros"], r["total"]),
            (30, Decimal("600.00"), Decimal("60.00"), Decimal("6.00"), Decimal("666.00")),
        )

    def test_quitada(self):
        self.pagar("1000")
        r = calcular_atraso(self.cobranca, date(2027, 3, 1))
        self.assertEqual((r["dias"], r["total"]), (0, Decimal("0.00")))

    def test_estorno_reabre_saldo(self):
        self.pagar("1000")
        self.pagar("-1000")
        self.assertEqual(self.cobranca.saldo(), 1000)

    def test_pagamento_nao_apaga(self):
        with self.assertRaises(ValidationError):
            self.pagar("10").delete()

    def test_quitacao_com_atraso_cobra_multa_e_juros_ate_pagamento(self):
        self.pagar("1000", data=date(2027, 2, 9))
        r = calcular_atraso(self.cobranca, date(2027, 3, 1))
        self.assertEqual(
            (r["dias"], r["saldo"], r["multa"], r["juros"], r["total"]),
            (30, Decimal("0.00"), Decimal("100.00"), Decimal("10.00"), Decimal("110.00")),
        )

    def test_quitacao_com_atraso_e_encargos_zera_total(self):
        self.pagar("1110", data=date(2027, 2, 9))
        r = calcular_atraso(self.cobranca, date(2027, 3, 1))
        self.assertEqual(
            (r["dias"], r["saldo"], r["multa"], r["juros"], r["total"]),
            (0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00"), Decimal("0.00")),
        )

    def test_pagamento_parcial_apos_vencimento(self):
        self.pagar("400", data=date(2027, 1, 20))
        r = calcular_atraso(self.cobranca, date(2027, 2, 9))
        self.assertEqual(
            (r["dias"], r["saldo"], r["multa"], r["juros"], r["total"]),
            (30, Decimal("600.00"), Decimal("100.00"), Decimal("7.33"), Decimal("707.33")),
        )

    def test_estorno_pagamento_no_vencimento_recalcula_atraso(self):
        self.pagar("1000", data=date(2027, 1, 10))
        self.pagar("-1000", data=date(2027, 1, 15))
        r = calcular_atraso(self.cobranca, date(2027, 2, 9))
        self.assertEqual(
            (r["dias"], r["saldo"], r["multa"], r["juros"], r["total"]),
            (30, Decimal("1000.00"), Decimal("100.00"), Decimal("10.00"), Decimal("1110.00")),
        )

    def test_estorno_pagamento_em_atraso_preserva_pagamento_no_prazo(self):
        self.pagar("400", data=date(2027, 1, 10))
        self.pagar("600", data=date(2027, 1, 20))
        self.pagar("-600", data=date(2027, 1, 25))
        r = calcular_atraso(self.cobranca, date(2027, 2, 9))
        self.assertEqual(
            (r["dias"], r["saldo"], r["multa"], r["juros"], r["total"]),
            (30, Decimal("600.00"), Decimal("60.00"), Decimal("6.00"), Decimal("666.00")),
        )

    def test_vencimento_meses_curtos_e_ano_bissexto(self):
        imovel_2 = Imovel.objects.create(
            proprietario=self.dono, apelido="Casa 2", endereco="Rua Teste 2"
        )
        contrato_31 = Contrato.objects.create(
            imovel=imovel_2,
            inquilino=self.inquilino,
            inicio=date(2027, 1, 1),
            fim=date(2029, 12, 31),
            valor=Decimal("1000"),
            dia_vencimento=31,
        )
        gerar_cobrancas(2027, 1)
        gerar_cobrancas(2027, 2)
        gerar_cobrancas(2027, 4)
        gerar_cobrancas(2028, 2)

        vencimentos = list(
            Cobranca.objects.filter(contrato=contrato_31)
            .order_by("competencia")
            .values_list("vencimento", flat=True)
        )
        self.assertEqual(
            vencimentos,
            [
                date(2027, 1, 31),
                date(2027, 2, 28),
                date(2027, 4, 30),
                date(2028, 2, 29),
            ],
        )

        contrato_31.dia_vencimento = 32
        with self.assertRaises(ValidationError):
            contrato_31.full_clean()
        contrato_31.dia_vencimento = 0
        with self.assertRaises(ValidationError):
            contrato_31.full_clean()


class ValidacoesEFormulariosTests(TestCase):
    def setUp(self):
        self.dono = get_user_model().objects.create_user(
            username="dono_validacao", password="SenhaForteTeste!123"
        )
        self.imovel = Imovel.objects.create(
            proprietario=self.dono, apelido="Apto 1", endereco="Av. Central"
        )
        self.inquilino = Pessoa.objects.create(
            proprietario=self.dono, nome="Fictício", cpf="52998224725"
        )

    def test_cpf_aceita_pontuacao_salva_digitos_e_exibe_formatado(self):
        form_pontuado = PessoaForm(
            data={"nome": "Maria Silva", "cpf": "111.444.777-35", "email": ""},
            proprietario=self.dono,
        )
        self.assertTrue(form_pontuado.is_valid(), form_pontuado.errors)
        pessoa = form_pontuado.save()
        self.assertEqual(pessoa.cpf, "11144477735")
        self.assertEqual(formatar_cpf(pessoa.cpf), "111.444.777-35")
        self.assertEqual(
            PessoaForm(instance=pessoa, proprietario=self.dono).initial["cpf"],
            "111.444.777-35",
        )

        form_sem_pontuacao = PessoaForm(
            data={"nome": "João Souza", "cpf": "11144477735", "email": ""},
            proprietario=self.dono,
        )
        self.assertFalse(form_sem_pontuacao.is_valid())

        form_invalido = PessoaForm(
            data={"nome": "Teste", "cpf": "529a8224725", "email": ""},
            proprietario=self.dono,
        )
        self.assertFalse(form_invalido.is_valid())

    def test_nome_aceita_letras_acentos_espaco_hifen_apostrofo(self):
        for valido in ("João da Silva", "Ana-Clara", "Maria d'Ávila", "José O'Connor"):
            validar_nome(valido)
        for invalido in ("João 123", "Ana@", "---", "   "):
            with self.assertRaises(ValidationError):
                validar_nome(invalido)

    def test_indice_reajuste_opcoes_permitidas(self):
        self.assertEqual(
            list(Contrato.IndiceReajuste.values),
            ["IPCA", "IGP-M", "INPC", "IVAR", "nenhum"],
        )
        contrato = Contrato(
            imovel=self.imovel,
            inquilino=self.inquilino,
            inicio=date(2027, 1, 1),
            fim=date(2028, 1, 1),
            valor=Decimal("1000"),
            dia_vencimento=10,
            indice_reajuste="OUTRO",
        )
        with self.assertRaises(ValidationError):
            contrato.full_clean()

    def test_multa_e_juros_nao_negativos_com_teto_configuravel(self):
        contrato = Contrato(
            imovel=self.imovel,
            inquilino=self.inquilino,
            inicio=date(2027, 1, 1),
            fim=date(2028, 1, 1),
            valor=Decimal("1000"),
            dia_vencimento=10,
            multa_pct=Decimal("-1"),
            juros_mes_pct=Decimal("0"),
        )
        with self.assertRaises(ValidationError):
            contrato.full_clean()

        contrato.multa_pct = Decimal("0")
        contrato.juros_mes_pct = Decimal("-0.1")
        with self.assertRaises(ValidationError):
            contrato.full_clean()

        with override_settings(
            MULTA_MAX_PCT=Decimal("2"), JUROS_MES_MAX_PCT=Decimal("0.5")
        ):
            contrato.multa_pct = Decimal("2.01")
            contrato.juros_mes_pct = Decimal("0.50")
            with self.assertRaises(ValidationError):
                contrato.full_clean()

            contrato.multa_pct = Decimal("2.00")
            contrato.juros_mes_pct = Decimal("0.51")
            with self.assertRaises(ValidationError):
                contrato.full_clean()

            contrato.multa_pct = Decimal("2.00")
            contrato.juros_mes_pct = Decimal("0.50")
            contrato.full_clean()

    def test_decimais_localizados_com_separador_milhar(self):
        self.assertTrue(settings.USE_THOUSAND_SEPARATOR)
        self.assertEqual(
            number_format(Decimal("1500.50"), decimal_pos=2, use_l10n=True),
            "1.500,50",
        )

        contrato_form = ContratoForm(
            data={
                "imovel": self.imovel.pk,
                "inquilino": self.inquilino.pk,
                "inicio": "01/01/2027",
                "fim": "01/01/2028",
                "valor": "1.500,50",
                "dia_vencimento": "10",
                "indice_reajuste": "IPCA",
                "multa_pct": "10,00",
                "juros_mes_pct": "0,50",
                "garantia": "nenhuma",
                "ativo": "on",
            }
        )
        self.assertTrue(contrato_form.fields["valor"].localize)
        self.assertTrue(contrato_form.fields["multa_pct"].localize)
        self.assertTrue(contrato_form.fields["juros_mes_pct"].localize)
        self.assertTrue(CobrancaForm().fields["valor"].localize)
        self.assertTrue(PagamentoForm().fields["valor"].localize)
        self.assertTrue(contrato_form.is_valid(), contrato_form.errors)
        self.assertEqual(contrato_form.cleaned_data["valor"], Decimal("1500.50"))
        self.assertEqual(contrato_form.cleaned_data["multa_pct"], Decimal("10.00"))
        self.assertEqual(contrato_form.cleaned_data["juros_mes_pct"], Decimal("0.50"))
