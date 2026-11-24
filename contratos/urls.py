from django.urls import path

from . import views

app_name = "contratos"

urlpatterns = [
    path("novo/<int:aluno_pk>/", views.criar, name="criar"),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/renovar/", views.renovar, name="renovar"),
    path("<int:pk>/encerrar/", views.encerrar, name="encerrar"),
]
