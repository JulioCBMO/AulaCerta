from django.urls import path

from . import views

app_name = "relatorios"

urlpatterns = [
    path("alunos/", views.alunos, name="alunos"),
    path("aulas/", views.aulas, name="aulas"),
    path("financeiro/", views.financeiro, name="financeiro"),
    path("financeiro/<int:ano>/<int:mes>/", views.financeiro_detalhe, name="financeiro_detalhe"),
]
