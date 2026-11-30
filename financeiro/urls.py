from django.urls import path

from . import views

app_name = "financeiro"

urlpatterns = [
    path("mensalidades/", views.listar_mensalidades, name="mensalidades"),
    path("mensalidades/<int:mensalidade_id>/pagar/", views.registrar_pagamento, name="pagar"),
    path("mensalidades/nova/", views.nova_mensalidade, name="nova"),
    path("mensalidades/nova/<int:aluno_pk>/", views.nova_mensalidade, name="nova_do_aluno"),
    path("mensalidades/<int:mensalidade_id>/editar/", views.editar_mensalidade, name="editar"),
    path("inadimplentes/", views.identificar_inadimplentes, name="inadimplentes"),
    path("pagamentos/", views.pagamentos, name="pagamentos"),
    path("pendencias/", views.pendencias, name="pendencias"),
    path("aluno/<int:aluno_pk>/historico/", views.historico_financeiro, name="historico"),
]
