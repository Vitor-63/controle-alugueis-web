from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views

app_name = "alugueis"

urlpatterns = [
    path("health/", views.health, name="health"),
    path(
        "entrar/",
        LoginView.as_view(
            template_name="alugueis/entrar.html",
            redirect_authenticated_user=True,
        ),
        name="entrar",
    ),
    path("cadastro/", views.cadastro, name="cadastro"),
    path("sair/", LogoutView.as_view(), name="logout"),
    path("feedback/", views.feedback, name="feedback"),
    path("", views.painel, name="painel"),
    path("imoveis/", views.imoveis_lista, name="imoveis"),
    path("imoveis/novo/", views.imovel_form, name="imovel_novo"),
    path("imoveis/<int:pk>/editar/", views.imovel_form, name="imovel_editar"),
    path("imoveis/<int:pk>/excluir/", views.imovel_excluir, name="imovel_excluir"),
    path("pessoas/", views.pessoas_lista, name="pessoas"),
    path("pessoas/nova/", views.pessoa_form, name="pessoa_nova"),
    path("pessoas/<int:pk>/editar/", views.pessoa_form, name="pessoa_editar"),
    path("contratos/", views.contratos_lista, name="contratos"),
    path("contratos/novo/", views.contrato_form, name="contrato_novo"),
    path("contratos/<int:pk>/editar/", views.contrato_form, name="contrato_editar"),
    path("cobrancas/", views.cobrancas_lista, name="cobrancas"),
    path("cobrancas/gerar/", views.cobrancas_gerar, name="cobrancas_gerar"),
    path("pagamentos/", views.pagamentos_lista, name="pagamentos"),
    path("pagamentos/novo/", views.pagamento_novo, name="pagamento_novo"),
]
