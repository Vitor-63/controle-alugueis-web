from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Exists, OuterRef, ProtectedError, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    CadastroUsuarioForm,
    ContratoForm,
    FeedbackForm,
    ImovelForm,
    PagamentoLancamentoForm,
    PessoaForm,
)
from .models import Cobranca, Contrato, Imovel, Pagamento, Pessoa
from .services import calcular_atraso, gerar_cobrancas

ZERO = Decimal("0.00")
LIMITE_PENDENCIAS_PAINEL = 5


def _classificar_cobranca(cobranca, hoje):
    info = calcular_atraso(cobranca, hoje)
    if info["total"] == ZERO:
        status_codigo = "quitada"
        status_rotulo = "Quitada"
    elif info["dias"] > 0:
        status_codigo = "atrasada"
        status_rotulo = "Em atraso"
    else:
        status_codigo = "aberta"
        status_rotulo = "Em aberto"
    return {
        "obj": cobranca,
        "dias": info["dias"],
        "saldo": info["saldo"],
        "multa": info["multa"],
        "juros": info["juros"],
        "total": info["total"],
        "status_codigo": status_codigo,
        "status_rotulo": status_rotulo,
    }


def _parsear_competencia(valor_mes, hoje):
    """Aceita YYYY-MM da querystring; se ausente ou inválido, usa o mês atual."""
    if valor_mes:
        try:
            ano_str, mes_str = valor_mes.split("-")
            ano, mes = int(ano_str), int(mes_str)
            if 1 <= mes <= 12 and 2000 <= ano <= 2100:
                return date(ano, mes, 1)
        except (ValueError, TypeError):
            pass
    return date(hoje.year, hoje.month, 1)


def health(request):
    """Verificação simples de disponibilidade para balanceadores e Cloud Run."""
    return JsonResponse({"status": "ok"})


def cadastro(request):
    if request.user.is_authenticated:
        return redirect("alugueis:painel")
    form = CadastroUsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(
            request,
            "Conta criada com sucesso! Seus imóveis, inquilinos e contratos são totalmente privados.",
        )
        return redirect("alugueis:painel")
    return render(request, "alugueis/cadastro.html", {"form": form})


@login_required
def painel(request):
    hoje = timezone.localdate()
    usuario = request.user
    competencia_atual = date(hoje.year, hoje.month, 1)
    cobrancas_qs = (
        Cobranca.objects.filter(contrato__imovel__proprietario=usuario)
        .select_related("contrato__imovel", "contrato__inquilino")
        .order_by("vencimento", "pk")
    )

    todas = [_classificar_cobranca(c, hoje) for c in cobrancas_qs]
    do_mes = [item for item in todas if item["obj"].competencia == competencia_atual]

    total_a_receber = sum((item["obj"].valor for item in do_mes), ZERO)
    total_recebido = (
        Pagamento.objects.filter(
            cobranca__contrato__imovel__proprietario=usuario,
            cobranca__competencia=competencia_atual,
            data__lte=hoje,
        ).aggregate(t=Sum("valor"))["t"]
        or ZERO
    )
    total_recebido = max(total_recebido, ZERO)

    atrasadas = [item for item in todas if item["status_codigo"] == "atrasada"]
    abertas_mes = [item for item in do_mes if item["status_codigo"] == "aberta"]
    total_atraso = sum((item["total"] for item in atrasadas), ZERO)
    total_multa = sum((item["multa"] for item in atrasadas), ZERO)
    total_juros = sum((item["juros"] for item in atrasadas), ZERO)
    total_aberto_mes = sum((item["saldo"] for item in abertas_mes), ZERO)

    contratos_ativos = Contrato.objects.filter(
        imovel__proprietario=usuario, ativo=True
    ).count()
    total_cobrancas_mes = len(do_mes)
    quitadas_mes = sum(1 for item in do_mes if item["status_codigo"] == "quitada")
    taxa_adimplencia = (
        (Decimal(quitadas_mes) / Decimal(total_cobrancas_mes) * Decimal("100"))
        if total_cobrancas_mes
        else Decimal("100.00")
    )

    maior_barra = max(total_recebido, total_aberto_mes, total_atraso, Decimal("1"))
    barras_mes = [
        {
            "rotulo": "Recebido",
            "valor": total_recebido,
            "classe": "bar-success",
            "pct": int((total_recebido / maior_barra) * 100) if total_recebido else 0,
        },
        {
            "rotulo": "Em aberto",
            "valor": total_aberto_mes,
            "classe": "bar-warning",
            "pct": int((total_aberto_mes / maior_barra) * 100) if total_aberto_mes else 0,
        },
        {
            "rotulo": "Em atraso",
            "valor": total_atraso,
            "classe": "bar-error",
            "pct": int((total_atraso / maior_barra) * 100) if total_atraso else 0,
        },
    ]

    # Pendências do mês: prioriza atrasadas e depois em aberto; contador bate exatamente com a fila exibida.
    pendencias_todas = atrasadas + [
        item for item in do_mes if item["status_codigo"] == "aberta"
    ]
    pendencias_visiveis = pendencias_todas[:LIMITE_PENDENCIAS_PAINEL]

    contexto = {
        "aba": "painel",
        "competencia_atual": competencia_atual,
        "total_a_receber": total_a_receber,
        "total_recebido": total_recebido,
        "total_atraso": total_atraso,
        "total_multa": total_multa,
        "total_juros": total_juros,
        "contratos_ativos": contratos_ativos,
        "taxa_adimplencia": taxa_adimplencia,
        "barras_mes": barras_mes,
        "pendencias": pendencias_visiveis,
        "pendencias_visiveis_qtd": len(pendencias_visiveis),
        "pendencias_total_qtd": len(pendencias_todas),
        "tem_imoveis": Imovel.objects.filter(proprietario=usuario).exists(),
    }
    return render(request, "alugueis/painel.html", contexto)


@login_required
def imoveis_lista(request):
    busca = request.GET.get("q", "").strip()
    filtro = request.GET.get("status", "todos")
    contrato_ativo_qs = Contrato.objects.filter(imovel=OuterRef("pk"), ativo=True)
    qualquer_contrato_qs = Contrato.objects.filter(imovel=OuterRef("pk"))

    imoveis = (
        Imovel.objects.filter(proprietario=request.user)
        .annotate(
            tem_contrato_ativo=Exists(contrato_ativo_qs),
            tem_contrato=Exists(qualquer_contrato_qs),
        )
        .prefetch_related("contrato_set__inquilino")
        .order_by("apelido")
    )
    if busca:
        imoveis = imoveis.filter(Q(apelido__icontains=busca) | Q(endereco__icontains=busca))
    if filtro == "alugado":
        imoveis = imoveis.filter(tem_contrato_ativo=True)
    elif filtro == "disponivel":
        imoveis = imoveis.filter(tem_contrato_ativo=False)

    itens = []
    for imovel in imoveis:
        contrato_ativo = next((c for c in imovel.contrato_set.all() if c.ativo), None)
        itens.append({"obj": imovel, "contrato_ativo": contrato_ativo})

    return render(
        request,
        "alugueis/imoveis.html",
        {"aba": "imoveis", "itens": itens, "busca": busca, "filtro": filtro},
    )


@login_required
def imovel_form(request, pk=None):
    imovel = get_object_or_404(Imovel, pk=pk, proprietario=request.user) if pk else None
    form = ImovelForm(request.POST or None, instance=imovel)
    if request.method == "POST" and form.is_valid():
        registro = form.save(commit=False)
        registro.proprietario = request.user
        registro.save()
        acao = "atualizado" if pk else "cadastrado"
        messages.success(request, f"Imóvel {acao} com sucesso.")
        return redirect("alugueis:imoveis")
    return render(
        request,
        "alugueis/form_generico.html",
        {
            "aba": "imoveis",
            "titulo": "Editar imóvel" if pk else "Novo imóvel",
            "subtitulo": "Identifique o imóvel com um apelido curto e o endereço completo.",
            "form": form,
            "voltar_url": "alugueis:imoveis",
            "botao_salvar": "Salvar imóvel",
        },
    )


@login_required
def imovel_excluir(request, pk):
    imovel = get_object_or_404(Imovel, pk=pk, proprietario=request.user)
    if imovel.contrato_set.exists():
        messages.error(
            request,
            "Este imóvel possui contrato vinculado e não pode ser excluído.",
        )
        return redirect("alugueis:imoveis")
    if request.method == "POST":
        try:
            apelido = imovel.apelido
            imovel.delete()
            messages.success(request, f'Imóvel "{apelido}" excluído.')
        except ProtectedError:
            messages.error(
                request,
                "Este imóvel possui contrato vinculado e não pode ser excluído.",
            )
        return redirect("alugueis:imoveis")
    return render(
        request,
        "alugueis/confirmar_exclusao.html",
        {
            "aba": "imoveis",
            "titulo": f'Excluir imóvel "{imovel.apelido}"?',
            "descricao": f"Endereço: {imovel.endereco}. Essa ação não pode ser desfeita.",
            "voltar_url": "alugueis:imoveis",
        },
    )


@login_required
def pessoas_lista(request):
    busca = request.GET.get("q", "").strip()
    pessoas = (
        Pessoa.objects.filter(proprietario=request.user)
        .prefetch_related("contrato_set__imovel")
        .order_by("nome")
    )
    if busca:
        busca_digitos = "".join(ch for ch in busca if ch.isdigit())
        filtro = Q(nome__icontains=busca) | Q(email__icontains=busca)
        if busca_digitos:
            filtro |= Q(cpf__icontains=busca_digitos)
        pessoas = pessoas.filter(filtro)

    itens = []
    for pessoa in pessoas:
        contratos_ativos = [c for c in pessoa.contrato_set.all() if c.ativo]
        itens.append({"obj": pessoa, "contratos_ativos": contratos_ativos})

    return render(
        request,
        "alugueis/pessoas.html",
        {"aba": "pessoas", "itens": itens, "busca": busca},
    )


@login_required
def pessoa_form(request, pk=None):
    pessoa = get_object_or_404(Pessoa, pk=pk, proprietario=request.user) if pk else None
    form = PessoaForm(request.POST or None, instance=pessoa, proprietario=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        acao = "atualizada" if pk else "cadastrada"
        messages.success(request, f"Pessoa {acao} com sucesso.")
        return redirect("alugueis:pessoas")
    return render(
        request,
        "alugueis/form_generico.html",
        {
            "aba": "pessoas",
            "titulo": "Editar pessoa" if pk else "Nova pessoa",
            "subtitulo": "O nome aceita apenas letras, acentos, espaço, hífen e apóstrofo. O CPF pode ser digitado com ou sem pontuação.",
            "form": form,
            "voltar_url": "alugueis:pessoas",
            "botao_salvar": "Salvar pessoa",
        },
    )


@login_required
def contratos_lista(request):
    filtro = request.GET.get("status", "todos")
    contratos = (
        Contrato.objects.filter(imovel__proprietario=request.user)
        .select_related("imovel", "inquilino")
        .order_by("-ativo", "imovel__apelido")
    )
    if filtro == "ativos":
        contratos = contratos.filter(ativo=True)
    elif filtro == "encerrados":
        contratos = contratos.filter(ativo=False)
    return render(
        request,
        "alugueis/contratos.html",
        {"aba": "contratos", "contratos": contratos, "filtro": filtro},
    )


@login_required
def contrato_form(request, pk=None):
    contrato = (
        get_object_or_404(Contrato, pk=pk, imovel__proprietario=request.user)
        if pk
        else None
    )
    form = ContratoForm(
        request.POST or None, instance=contrato, proprietario=request.user
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        acao = "atualizado" if pk else "criado"
        messages.success(request, f"Contrato {acao} com sucesso.")
        return redirect("alugueis:contratos")
    return render(
        request,
        "alugueis/form_generico.html",
        {
            "aba": "contratos",
            "titulo": "Editar contrato" if pk else "Novo contrato",
            "subtitulo": "Comece escolhendo o imóvel, o inquilino e a vigência. Depois defina valor, vencimento (1 a 31), índice e encargos.",
            "form": form,
            "voltar_url": "alugueis:contratos",
            "botao_salvar": "Salvar contrato",
        },
    )


@login_required
def cobrancas_lista(request):
    hoje = timezone.localdate()
    mes_param = request.GET.get("mes", "")
    competencia = _parsear_competencia(mes_param, hoje) if mes_param else None
    filtro = request.GET.get("status", "todas")

    cobrancas_qs = (
        Cobranca.objects.filter(contrato__imovel__proprietario=request.user)
        .select_related("contrato__imovel", "contrato__inquilino")
        .order_by("-vencimento", "pk")
    )
    if competencia:
        cobrancas_qs = cobrancas_qs.filter(competencia=competencia)

    itens = [_classificar_cobranca(c, hoje) for c in cobrancas_qs]
    if filtro == "atrasadas":
        itens = [i for i in itens if i["status_codigo"] == "atrasada"]
    elif filtro == "abertas":
        itens = [i for i in itens if i["status_codigo"] == "aberta"]
    elif filtro == "quitadas":
        itens = [i for i in itens if i["status_codigo"] == "quitada"]

    competencia_form = competencia or date(hoje.year, hoje.month, 1)
    return render(
        request,
        "alugueis/cobrancas.html",
        {
            "aba": "cobrancas",
            "itens": itens,
            "filtro": filtro,
            "mes_selecionado": mes_param,
            "mes_padrao_gerar": competencia_form.strftime("%Y-%m"),
        },
    )


@login_required
@require_POST
def cobrancas_gerar(request):
    hoje = timezone.localdate()
    competencia = _parsear_competencia(request.POST.get("mes"), hoje)
    criadas = gerar_cobrancas(
        competencia.year, competencia.month, proprietario=request.user
    )
    if criadas:
        messages.success(
            request,
            f"{criadas} cobrança(s) criada(s) para {competencia:%m/%Y}.",
        )
    else:
        messages.info(
            request,
            f"Nenhuma nova cobrança criada para {competencia:%m/%Y} (já existiam ou não há contratos ativos na data).",
        )
    return redirect(f"/cobrancas/?mes={competencia:%Y-%m}")


@login_required
def pagamentos_lista(request):
    busca = request.GET.get("q", "").strip()
    mes_param = request.GET.get("mes", "").strip()
    pagamentos = (
        Pagamento.objects.filter(
            cobranca__contrato__imovel__proprietario=request.user
        )
        .select_related("cobranca__contrato__imovel", "cobranca__contrato__inquilino")
        .order_by("-data", "-pk")
    )

    if mes_param:
        hoje = timezone.localdate()
        comp = _parsear_competencia(mes_param, hoje)
        pagamentos = pagamentos.filter(data__year=comp.year, data__month=comp.month)
    if busca:
        pagamentos = pagamentos.filter(
            Q(cobranca__contrato__imovel__apelido__icontains=busca)
            | Q(cobranca__contrato__inquilino__nome__icontains=busca)
        )

    return render(
        request,
        "alugueis/pagamentos.html",
        {
            "aba": "pagamentos",
            "pagamentos": pagamentos,
            "busca": busca,
            "mes_selecionado": mes_param,
        },
    )


@login_required
def pagamento_novo(request):
    hoje = timezone.localdate()
    inicial = {"data": hoje, "tipo": PagamentoLancamentoForm.TipoLancamento.PAGAMENTO}
    cobranca_id = request.GET.get("cobranca")
    if cobranca_id and cobranca_id.isdigit():
        if Cobranca.objects.filter(
            pk=int(cobranca_id), contrato__imovel__proprietario=request.user
        ).exists():
            inicial["cobranca"] = int(cobranca_id)
    tipo_param = request.GET.get("tipo")
    if tipo_param in ("pagamento", "estorno"):
        inicial["tipo"] = tipo_param

    form = PagamentoLancamentoForm(
        request.POST or None, initial=inicial, proprietario=request.user
    )
    if request.method == "POST" and form.is_valid():
        lancamento = form.salvar()
        if lancamento.valor < 0:
            messages.success(
                request,
                "Estorno registrado no histórico imutável. O saldo e os encargos foram recalculados.",
            )
        else:
            messages.success(request, "Pagamento registrado com sucesso.")
        return redirect("alugueis:pagamentos")

    return render(
        request,
        "alugueis/form_generico.html",
        {
            "aba": "pagamentos",
            "titulo": "Registrar pagamento ou estorno",
            "subtitulo": (
                "Pagamentos são imutáveis: escolha 'Estorno' se precisar reverter um lançamento — "
                "o sistema aplica o sinal negativo automaticamente."
            ),
            "form": form,
            "voltar_url": "alugueis:pagamentos",
            "botao_salvar": "Confirmar lançamento",
        },
    )


@login_required
def feedback(request):
    form = FeedbackForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        registro = form.save(commit=False)
        registro.usuario = request.user
        registro.save()
        messages.success(request, "Obrigado pelo seu feedback!")
        return redirect("alugueis:painel")
    return render(
        request,
        "alugueis/form_generico.html",
        {
            "aba": "feedback",
            "titulo": "Enviar feedback",
            "subtitulo": "Sua opinião ajuda a deixar o sistema mais simples e claro para todos.",
            "form": form,
            "voltar_url": "alugueis:painel",
            "botao_salvar": "Enviar feedback",
        },
    )
