"""Auxiliares dos testes da Sprint 3 no financeiro (fábricas de cenário)."""
from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from financeiro.models import Mensalidade, Pagamento


def mes(deslocamento=0):
    """Primeiro dia do mês atual deslocado em `deslocamento` meses (negativo = passado)."""
    hoje = timezone.localdate()
    indice = hoje.year * 12 + hoje.month - 1 + deslocamento
    return date(indice // 12, indice % 12 + 1, 1)


def mensalidade(aluno, valor="300.00", competencia=None, vencimento=None, status=Mensalidade.Status.PENDENTE):
    """Mensalidade direto no banco (sem as regras do serviço): serve para montar cenários."""
    hoje = timezone.localdate()
    return Mensalidade.objects.create(
        aluno=aluno, competencia=competencia or hoje.replace(day=1), valor_total=Decimal(valor),
        data_vencimento=vencimento or hoje + timedelta(days=10), status=status,
    )


def pagar(mensalidade, valor, dia=None, forma="PIX"):
    """Pagamento pela mesma regra da tela (baixa a mensalidade e debita o saldo do aluno)."""
    return Pagamento.registrar(mensalidade, Decimal(valor), forma, data_pagamento=dia)


def dias(n):
    """Hoje deslocado em `n` dias (negativo = passado)."""
    return timezone.localdate() + timedelta(days=n)
