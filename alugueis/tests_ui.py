from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import ContratoForm, PagamentoLancamentoForm, PessoaForm
from .ia import dados_anonimos
from .models import Cobranca, Contrato, Feedback, Imovel, Pagamento, Pessoa
from .services import gerar_cobrancas


class InterfaceWebTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="usuario_teste", password="SenhaForteTeste!123"
        )
        self.client.force_login(self.usuario)

    def test_rotas_exigem_login(self):
        self.client.logout()
        rotas = (
            "alugueis:painel",
            "alugueis:imoveis",
            "alugueis:pessoas",
            "alugueis:contratos",
            "alugueis:cobrancas",
            "alugueis:pagamentos",
            "alugueis:pagamento_novo",
            "alugueis:feedback",
        )
        for rota in rotas:
            resposta = self.client.get(reverse(rota))
            self.assertRedirects(
                resposta,
                f"/entrar/?next={reverse(rota)}",
                fetch_redirect_response=False,
            )

    def test_estados_vazios_renderizam_sem_erro(self):
        for rota in (
            "alugueis:painel",
            "alugueis:imoveis",
            "alugueis:pessoas",
            "alugueis:contratos",
            "alugueis:cobrancas",
            "alugueis:pagamentos",
        ):
            resposta = self.client.get(reverse(rota))
            self.assertEqual(resposta.status_code, 200)

    def test_painel_contador_pendencias_e_acoes_nativas(self):
        hoje = timezone.localdate()
        imovel = Imovel.objects.create(
            proprietario=self.usuario, apelido="Casa 1", endereco="Rua A, 10"
        )
        pessoa = Pessoa.objects.create(
            proprietario=self.usuario, nome="Maria Silva", cpf="52998224725"
        )
        Contrato.objects.create(
            imovel=imovel,
            inquilino=pessoa,
            inicio=date(hoje.year - 1, 1, 1),
            fim=date(hoje.year + 1, 12, 31),
            valor=Decimal("1500.50"),
            dia_vencimento=10,
            multa_pct=Decimal("10"),
            juros_mes_pct=Decimal("1"),
        )
        gerar_cobrancas(hoje.year, hoje.month, proprietario=self.usuario)

        resposta = self.client.get(reverse("alugueis:painel"))
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.context["pendencias_visiveis_qtd"], 1)
        self.assertContains(resposta, "Exibindo 1 pendência(s)")
        self.assertContains(resposta, "R$ 1.500,50")
        self.assertContains(resposta, 'href="/contratos/novo/"')
        # Usuário comum não vê botão Admin.
        self.assertNotContains(resposta, 'href="/admin/"')

    def test_imoveis_filtro_e_protecao_exclusao(self):
        alugado = Imovel.objects.create(
            proprietario=self.usuario, apelido="Casa Alugada", endereco="Rua 1"
        )
        disponivel = Imovel.objects.create(
            proprietario=self.usuario, apelido="Casa Livre", endereco="Rua 2"
        )
        pessoa = Pessoa.objects.create(
            proprietario=self.usuario, nome="João Souza", cpf="11144477735"
        )
        Contrato.objects.create(
            imovel=alugado,
            inquilino=pessoa,
            inicio=date(2026, 1, 1),
            fim=date(2028, 12, 31),
            valor=Decimal("1000.00"),
            dia_vencimento=10,
        )

        resp_disp = self.client.get(reverse("alugueis:imoveis") + "?status=disponivel")
        self.assertContains(resp_disp, "Casa Livre")
        self.assertNotContains(resp_disp, "Casa Alugada")
        self.assertContains(
            resp_disp, reverse("alugueis:imovel_excluir", args=[disponivel.pk])
        )

        self.client.post(reverse("alugueis:imovel_excluir", args=[alugado.pk]))
        self.assertTrue(Imovel.objects.filter(pk=alugado.pk).exists())

        self.client.post(reverse("alugueis:imovel_excluir", args=[disponivel.pk]))
        self.assertFalse(Imovel.objects.filter(pk=disponivel.pk).exists())

    def test_pessoas_exibe_cpf_formatado_e_link_editar(self):
        pessoa = Pessoa.objects.create(
            proprietario=self.usuario, nome="Ana Clara", cpf="52998224725"
        )
        resposta = self.client.get(reverse("alugueis:pessoas"))
        self.assertContains(resposta, "529.982.247-25")
        self.assertContains(resposta, reverse("alugueis:pessoa_editar", args=[pessoa.pk]))

    def test_contratos_ordem_campos_e_filtro_status(self):
        self.assertEqual(
            list(ContratoForm(proprietario=self.usuario).fields.keys())[:4],
            ["imovel", "inquilino", "inicio", "fim"],
        )
        imovel_1 = Imovel.objects.create(
            proprietario=self.usuario, apelido="Imóvel Ativo", endereco="Rua A"
        )
        imovel_2 = Imovel.objects.create(
            proprietario=self.usuario, apelido="Imóvel Antigo", endereco="Rua B"
        )
        pessoa = Pessoa.objects.create(
            proprietario=self.usuario, nome="Carlos Lima", cpf="52998224725"
        )
        Contrato.objects.create(
            imovel=imovel_1,
            inquilino=pessoa,
            inicio=date(2026, 1, 1),
            fim=date(2028, 12, 31),
            valor=Decimal("1000"),
            dia_vencimento=10,
            ativo=True,
        )
        Contrato.objects.create(
            imovel=imovel_2,
            inquilino=pessoa,
            inicio=date(2024, 1, 1),
            fim=date(2025, 12, 31),
            valor=Decimal("900"),
            dia_vencimento=10,
            ativo=False,
        )
        resp_encerrados = self.client.get(
            reverse("alugueis:contratos") + "?status=encerrados"
        )
        self.assertContains(resp_encerrados, "Imóvel Antigo")
        self.assertNotContains(resp_encerrados, "Imóvel Ativo")

    def test_cobrancas_gerar_post_e_pagamento_estorno_guiado(self):
        imovel = Imovel.objects.create(
            proprietario=self.usuario, apelido="Casa 3", endereco="Rua C"
        )
        pessoa = Pessoa.objects.create(
            proprietario=self.usuario, nome="Beatriz Dias", cpf="52998224725"
        )
        Contrato.objects.create(
            imovel=imovel,
            inquilino=pessoa,
            inicio=date(2026, 1, 1),
            fim=date(2028, 12, 31),
            valor=Decimal("1200.00"),
            dia_vencimento=10,
        )

        self.assertEqual(
            self.client.get(reverse("alugueis:cobrancas_gerar")).status_code, 405
        )
        self.client.post(reverse("alugueis:cobrancas_gerar"), {"mes": "2026-12"})
        cobranca = Cobranca.objects.get()
        self.assertEqual(cobranca.valor, Decimal("1200.00"))

        form_pag = PagamentoLancamentoForm(
            data={
                "tipo": "pagamento",
                "cobranca": cobranca.pk,
                "data": "2026-12-10",
                "valor": "1.200,00",
            },
            proprietario=self.usuario,
        )
        self.assertTrue(form_pag.is_valid(), form_pag.errors)
        form_pag.salvar()
        self.assertEqual(cobranca.saldo(), Decimal("0.00"))

        form_estorno_sem_conf = PagamentoLancamentoForm(
            data={
                "tipo": "estorno",
                "cobranca": cobranca.pk,
                "data": "2026-12-12",
                "valor": "1.200,00",
            },
            proprietario=self.usuario,
        )
        self.assertFalse(form_estorno_sem_conf.is_valid())
        self.assertIn("confirmar_estorno", form_estorno_sem_conf.errors)

        form_estorno = PagamentoLancamentoForm(
            data={
                "tipo": "estorno",
                "cobranca": cobranca.pk,
                "data": "2026-12-12",
                "valor": "1.200,00",
                "confirmar_estorno": "on",
            },
            proprietario=self.usuario,
        )
        self.assertTrue(form_estorno.is_valid(), form_estorno.errors)
        estorno = form_estorno.salvar()
        self.assertEqual(estorno.valor, Decimal("-1200.00"))
        self.assertEqual(cobranca.saldo(), Decimal("1200.00"))
        self.assertEqual(Pagamento.objects.count(), 2)


class PerfilNormalEIsolamentoTests(TestCase):
    def test_cadastro_cria_perfil_normal_sem_acesso_admin(self):
        resposta = self.client.post(
            reverse("alugueis:cadastro"),
            {
                "username": "nova_pessoa_teste",
                "email": "ficticio@example.com",
                "password1": "SenhaMuitoForte!2026",
                "password2": "SenhaMuitoForte!2026",
            },
        )
        self.assertRedirects(resposta, reverse("alugueis:painel"))
        usuario = get_user_model().objects.get(username="nova_pessoa_teste")
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)
        self.assertTrue(usuario.is_active)

        # Usuário comum não acessa o admin Django.
        resp_admin = self.client.get("/admin/")
        self.assertEqual(resp_admin.status_code, 302)
        self.assertIn("/admin/login/", resp_admin.url)

    def test_isolamento_total_entre_usuarios_e_mesmo_cpf_permitido(self):
        usuario_a = get_user_model().objects.create_user(
            username="conta_a", password="SenhaForteTeste!123"
        )
        usuario_b = get_user_model().objects.create_user(
            username="conta_b", password="SenhaForteTeste!123"
        )

        imovel_a = Imovel.objects.create(
            proprietario=usuario_a, apelido="Casa Secreta A", endereco="Rua A"
        )
        pessoa_a = Pessoa.objects.create(
            proprietario=usuario_a, nome="Inquilino A", cpf="52998224725"
        )
        contrato_a = Contrato.objects.create(
            imovel=imovel_a,
            inquilino=pessoa_a,
            inicio=date(2026, 1, 1),
            fim=date(2028, 12, 31),
            valor=Decimal("1000.00"),
            dia_vencimento=10,
        )
        gerar_cobrancas(2026, 12, proprietario=usuario_a)
        cobranca_a = Cobranca.objects.get()

        # Conta B pode cadastrar o MESMO CPF fictício sem saber que existe em A.
        form_b = PessoaForm(
            data={"nome": "Inquilino B", "cpf": "529.982.247-25", "email": ""},
            proprietario=usuario_b,
        )
        self.assertTrue(form_b.is_valid(), form_b.errors)
        pessoa_b = form_b.save()
        imovel_b = Imovel.objects.create(
            proprietario=usuario_b, apelido="Casa B", endereco="Rua B"
        )

        # Não permite vincular imóvel de A com inquilino de B nem no modelo.
        contrato_cruzado = Contrato(
            imovel=imovel_a,
            inquilino=pessoa_b,
            inicio=date(2026, 1, 1),
            fim=date(2028, 12, 31),
            valor=Decimal("1000.00"),
            dia_vencimento=10,
        )
        with self.assertRaises(ValidationError):
            contrato_cruzado.full_clean()

        # Conta B logada não vê, não edita, não exclui e não lança pagamento nos dados de A.
        self.client.force_login(usuario_b)
        self.assertNotContains(self.client.get(reverse("alugueis:imoveis")), "Casa Secreta A")
        self.assertNotContains(self.client.get(reverse("alugueis:pessoas")), "Inquilino A")
        self.assertNotContains(self.client.get(reverse("alugueis:contratos")), "Casa Secreta A")
        self.assertNotContains(self.client.get(reverse("alugueis:cobrancas")), "Casa Secreta A")

        self.assertEqual(
            self.client.get(reverse("alugueis:imovel_editar", args=[imovel_a.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("alugueis:imovel_excluir", args=[imovel_a.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("alugueis:pessoa_editar", args=[pessoa_a.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("alugueis:contrato_editar", args=[contrato_a.pk])).status_code,
            404,
        )

        # Pagamento na cobrança de A é rejeitado no formulário da conta B.
        form_pag_b = PagamentoLancamentoForm(
            data={
                "tipo": "pagamento",
                "cobranca": cobranca_a.pk,
                "data": "2026-12-10",
                "valor": "100,00",
            },
            proprietario=usuario_b,
        )
        self.assertFalse(form_pag_b.is_valid())

        # Gerar cobranças pela conta B não cria nada para contratos de A.
        self.client.post(reverse("alugueis:cobrancas_gerar"), {"mes": "2027-01"})
        self.assertEqual(
            Cobranca.objects.filter(contrato__imovel__proprietario=usuario_a).count(),
            1,
        )
        self.assertEqual(imovel_b.proprietario, usuario_b)

    def test_login_entrar_bloqueia_tentativas_via_axes(self):
        dados = {"username": "inexistente", "password": "errada"}
        for _ in range(5):
            resposta = self.client.post(reverse("alugueis:entrar"), dados)
        self.assertEqual(resposta.status_code, 429)

    def test_envio_feedback(self):
        usuario = get_user_model().objects.create_user(
            username="testador", password="SenhaForteTeste!123"
        )
        self.client.force_login(usuario)
        resposta = self.client.post(
            reverse("alugueis:feedback"),
            {"mensagem": "Gostei muito da tela de cobranças!"},
        )
        self.assertRedirects(resposta, reverse("alugueis:painel"))
        self.assertEqual(Feedback.objects.filter(usuario=usuario).count(), 1)

    def test_healthcheck_publico(self):
        resposta = self.client.get(reverse("alugueis:health"))
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"status": "ok"})

    def test_alternador_tema_presente_nas_telas(self):
        for rota in ("alugueis:entrar", "alugueis:cadastro"):
            resposta = self.client.get(reverse(rota))
            self.assertContains(resposta, 'id="btn-alternar-tema"')
            self.assertContains(resposta, "alugueis/theme.js")

        usuario = get_user_model().objects.create_user(
            username="usuario_tema", password="SenhaForteTeste!123"
        )
        self.client.force_login(usuario)
        resposta_painel = self.client.get(reverse("alugueis:painel"))
        self.assertContains(resposta_painel, 'id="btn-alternar-tema"')
        self.assertContains(resposta_painel, "alugueis/theme.js")

    def test_dados_anonimos_isolado_por_proprietario(self):
        usuario_a = get_user_model().objects.create_user(
            username="ia_a", password="SenhaForteTeste!123"
        )
        usuario_b = get_user_model().objects.create_user(
            username="ia_b", password="SenhaForteTeste!123"
        )
        imovel_a = Imovel.objects.create(
            proprietario=usuario_a, apelido="Casa A", endereco="Rua A"
        )
        pessoa_a = Pessoa.objects.create(
            proprietario=usuario_a, nome="Pessoa A", cpf="52998224725"
        )
        contrato_a = Contrato.objects.create(
            imovel=imovel_a,
            inquilino=pessoa_a,
            inicio=date(2020, 1, 1),
            fim=date(2030, 12, 31),
            valor=Decimal("1000.00"),
            dia_vencimento=10,
            multa_pct=Decimal("10"),
            juros_mes_pct=Decimal("1"),
        )
        gerar_cobrancas(2024, 1, proprietario=usuario_a)

        itens_a = dados_anonimos(proprietario=usuario_a)
        itens_b = dados_anonimos(proprietario=usuario_b)
        self.assertEqual(len(itens_a), 1)
        self.assertEqual(itens_a[0]["contrato"], contrato_a.pk)
        self.assertEqual(itens_b, [])
