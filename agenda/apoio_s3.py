"""Auxiliares dos testes da Sprint 3 na agenda (fábricas e fixtures)."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from agenda.models import Aula
from alunos.models import Aluno
from contratos import servicos
from contratos.models import Contrato


def criar_aluno(professor, nome="Maria Silva", cpf="12345678901", **extra):
    return Aluno.objects.create(professor=professor, nome=nome, cpf=cpf, telefone="83999999999", **extra)


def com_contrato(aluno, inicio=date(2026, 1, 1), valor="400.00"):
    return servicos.criar_contrato(
        aluno=aluno, modalidade=Contrato.Modalidade.MENSALIDADE, valor=Decimal(valor),
        carga_horaria_semanal=Decimal("2"), data_inicio=inicio,
    )


def local(dia, hora=14, minuto=0):
    """Instante no fuso local do projeto."""
    return timezone.make_aware(datetime(dia.year, dia.month, dia.day, hora, minuto))


def proxima_segunda(minimo_dias=10):
    """Uma segunda-feira daqui a pelo menos `minimo_dias` dias (sempre no futuro)."""
    dia = timezone.localdate() + timedelta(days=minimo_dias)
    return dia + timedelta(days=(7 - dia.weekday()) % 7)


def nova_aula(professor, aluno, inicio, duracao=60, **extra):
    """Aula direto no banco (sem as regras de agendamento): serve para montar cenários."""
    return Aula.objects.create(
        professor=professor, aluno=aluno, data_hora_inicio=inicio, duracao_minutos=duracao, **extra
    )


@pytest.fixture
def aluno(professor):
    return criar_aluno(professor)


@pytest.fixture
def aluno_do_outro(outro_professor):
    return criar_aluno(outro_professor, nome="Aluno Alheio", cpf="98765432100")
