"""
Todo formulário enviado (POST) sem nenhum campo deve voltar COM os erros.

Um QueryDict vazio é "falso"; o padrão `request.POST or None` fazia o formulário
ser tratado como não enviado e a tela voltava sem mensagem alguma.
"""
from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from agenda.apoio_s3 import aluno, com_contrato, criar_aluno, local, nova_aula  # noqa: F401
from financeiro.apoio_s3 import mensalidade


@pytest.fixture
def alvos(professor, aluno):
    contrato = com_contrato(aluno)
    aula = nova_aula(professor, aluno, timezone.now() + timedelta(days=3))
    pendente = mensalidade(aluno)
    return {
        "preferencias": reverse("accounts:preferencias_editar"),
        "contrato_novo": reverse("contratos:criar", args=[aluno.pk]),
        "contrato_renovar": reverse("contratos:renovar", args=[contrato.pk]),
        "contrato_encerrar": reverse("contratos:encerrar", args=[contrato.pk]),
        "aula_falta": reverse("agenda:registrar_falta", args=[aula.pk]),
        "aula_remarcar": reverse("agenda:remarcar", args=[aula.pk]),
        "aula_cancelar": reverse("agenda:cancelar", args=[aula.pk]),
        "recorrente": reverse("agenda:recorrente"),
        "mensalidade_nova": reverse("financeiro:nova_do_aluno", args=[aluno.pk]),
        "mensalidade_editar": reverse("financeiro:editar", args=[pendente.pk]),
    }


@pytest.mark.parametrize("nome", ["preferencias", "contrato_novo", "contrato_renovar", "contrato_encerrar",
                                  "aula_falta", "aula_remarcar", "aula_cancelar", "recorrente",
                                  "mensalidade_nova", "mensalidade_editar"])
def test_post_sem_dados_volta_com_erros(logado, alvos, nome):
    resposta = logado.post(alvos[nome], {})

    assert resposta.status_code == 200
    formulario = resposta.context["form"]
    assert formulario.is_bound and formulario.errors, f"{nome}: o formulário voltou sem erros"


def test_cadastro_de_conta_sem_dados_volta_com_erros(client, db):
    resposta = client.post(reverse("accounts:criar"), {})

    assert resposta.status_code == 200
    assert resposta.context["form"].is_bound and resposta.context["form"].errors
