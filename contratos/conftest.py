"""Fixtures e auxiliares dos testes de contratos."""
from datetime import date, datetime
from decimal import Decimal

import pytest
from django.utils import timezone

from agenda.models import Aula
from alunos.models import Aluno
from contratos import servicos
from contratos.models import Contrato


def criar_aluno(professor, nome="Maria Silva", cpf="12345678901", **extra):
    return Aluno.objects.create(professor=professor, nome=nome, cpf=cpf, telefone="83999999999", **extra)


@pytest.fixture
def aluno(professor):
    return criar_aluno(professor)


@pytest.fixture
def aluno_do_outro(outro_professor):
    return criar_aluno(outro_professor, nome="Aluno Alheio", cpf="98765432100")


def novo_contrato(aluno, *, valor="400.00", inicio=date(2026, 9, 1), modalidade=Contrato.Modalidade.MENSALIDADE,
                  carga="2"):
    return servicos.criar_contrato(
        aluno=aluno, modalidade=modalidade, valor=Decimal(valor),
        carga_horaria_semanal=Decimal(carga), data_inicio=inicio,
    )


@pytest.fixture
def contrato(aluno):
    return novo_contrato(aluno)


def aula_em(professor, aluno, dia, hora=10, minuto=0, status=Aula.Status.AGENDADA):
    """Aula direto no banco, no horário LOCAL informado (sem as regras de agendamento)."""
    inicio = timezone.make_aware(datetime(dia.year, dia.month, dia.day, hora, minuto))
    return Aula.objects.create(
        professor=professor, aluno=aluno, data_hora_inicio=inicio, duracao_minutos=60, status=status
    )
