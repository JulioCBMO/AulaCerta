from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("criar/", views.criar_conta, name="criar"),
    path("perfil/", views.perfil, name="perfil"),
    path("preferencias/", views.preferencias, name="preferencias"),
    path("preferencias/editar/", views.editar_preferencias, name="preferencias_editar"),
    path("senha/alterar/", views.AlterarSenhaView.as_view(), name="alterar_senha"),
    path("senha/esqueci/", views.SolicitarRedefinicaoView.as_view(), name="redefinir_solicitar"),
    path("senha/esqueci/enviado/", views.RedefinicaoEnviadaView.as_view(), name="redefinir_enviado"),
    path("senha/redefinir/<uidb64>/<token>/", views.NovaSenhaView.as_view(), name="redefinir_confirmar"),
    path("senha/redefinida/", views.RedefinicaoConcluidaView.as_view(), name="redefinir_concluido"),
]
