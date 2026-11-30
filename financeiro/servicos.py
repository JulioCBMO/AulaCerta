"""
Regras de negócio do financeiro (Épico D — Sprint 3).

Ficam aqui (e não nos formulários) para valerem para qualquer chamador: telas,
comandos e o seed. Cada operação que grava roda em uma transação e trava a
linha do aluno, de modo que dois cliques simultâneos não criem duas
mensalidades da mesma competência.

Decisão: a unicidade (aluno, competência) é garantida AQUI e não por uma
constraint no banco. Testes antigos do painel criam várias mensalidades do
mesmo aluno e competência de propósito (para provar que o JOIN da view de
indicadores não duplica valores), e uma constraint ainda recriaria a tabela
no SQLite, onde a view `dashboard_indicadores_financeiros` depende dela.
"""
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import transaction
from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from alunos.models import Aluno

from .models import Mensalidade, Pagamento

DIAS_TOLERANCIA_INADIMPLENCIA = 5
ZERO = Decimal("0.00")

MSG_DUPLICADA = "Já existe mensalidade deste aluno nesta competência."
MSG_PAGA = "Mensalidades pagas não podem ser alteradas."
MSG_VALOR = "O valor deve ser maior que zero."
MSG_ABAIXO_DO_PAGO = "O valor não pode ser menor que o já pago."

EM_DIA = "Em dia"
PENDENTE = "Pendente"
INADIMPLENTE = "Inadimplente"


# ------------------------------------------------------------------ sugestões
def primeiro_dia_do_mes(data):
    return data.replace(day=1)


def valor_sugerido(aluno):
    """Valor do contrato vigente do aluno (None quando não há contrato vigente)."""
    from contratos.models import Contrato  # import tardio: evita acoplamento na carga dos apps

    contrato = aluno.contratos.filter(situacao=Contrato.Situacao.VIGENTE).first()
    return contrato.valor_atual if contrato else None


def vencimento_sugerido(usuario, competencia):
    """O dia de vencimento das preferências do professor, no mês da competência."""
    from accounts.models import Professor

    dia = Professor.do_usuario(usuario).dia_vencimento_padrao
    return primeiro_dia_do_mes(competencia).replace(day=dia)  # o dia é 1–28: existe em todo mês


# ------------------------------------------------------------------ saldo
def total_em_aberto(aluno):
    """Soma do saldo das mensalidades ainda não pagas do aluno."""
    total = ZERO
    for mensalidade in com_pago(aluno.mensalidades.exclude(status=Mensalidade.Status.PAGO)):
        total += max(mensalidade.saldo_calculado, ZERO)
    return total


def recalcular_saldo_devedor(aluno):
    """
    `Aluno.saldo_devedor` passa a refletir exatamente o que está em aberto.

    Recalcular (em vez de somar e subtrair) deixa a operação idempotente: criar
    ou editar uma mensalidade nunca deixa o saldo diferente do que as
    cobranças mostram. `Pagamento.registrar` continua debitando como antes.
    """
    aluno.saldo_devedor = total_em_aberto(aluno)
    aluno.save(update_fields=["saldo_devedor"])
    return aluno.saldo_devedor


def com_pago(queryset):
    """Anota `pago` e `saldo_calculado` (uma consulta só, sem N+1)."""
    mensalidades = list(
        queryset.annotate(
            pago_total=Coalesce(
                Sum("pagamentos__valor_pago"), Value(ZERO), output_field=DecimalField(max_digits=12, decimal_places=2)
            )
        )
    )
    for mensalidade in mensalidades:
        mensalidade.saldo_calculado = mensalidade.valor_total - mensalidade.pago_total
    return mensalidades


# ------------------------------------------------------------------ vencidas
def marcar_vencidas(professor, hoje=None):
    """
    PENDENTE com vencimento anterior a hoje vira VENCIDO (US-30346, CA-MEN-04).

    O dia do vencimento ainda não é atraso. A inadimplência continua valendo só
    depois de DIAS_TOLERANCIA_INADIMPLENCIA dias. Devolve quantas mudaram.
    """
    hoje = hoje or timezone.localdate()
    return Mensalidade.objects.filter(
        aluno__professor=professor, status=Mensalidade.Status.PENDENTE, data_vencimento__lt=hoje,
    ).update(status=Mensalidade.Status.VENCIDO)


def marcar_vencidas_de_todos(hoje=None):
    """Para o comando agendado: todos os professores de uma vez."""
    hoje = hoje or timezone.localdate()
    return Mensalidade.objects.filter(
        status=Mensalidade.Status.PENDENTE, data_vencimento__lt=hoje,
    ).update(status=Mensalidade.Status.VENCIDO)


# ------------------------------------------------------------------ US-30346
def criar_mensalidade(*, aluno, competencia, valor_total, data_vencimento, observacoes=""):
    """
    US-30346. Lança a mensalidade (fica PENDENTE) e soma ao saldo devedor.

    A competência é normalizada para o dia 1; uma segunda mensalidade do mesmo
    aluno no mesmo mês é recusada (CA-MEN-02).
    """
    if valor_total is None or valor_total <= 0:
        raise ValidationError({"valor_total": MSG_VALOR})
    if competencia is None:
        raise ValidationError({"competencia": "Informe a competência."})
    if data_vencimento is None:
        raise ValidationError({"data_vencimento": "Informe a data de vencimento."})
    competencia = primeiro_dia_do_mes(competencia)

    with transaction.atomic():
        aluno = Aluno.objects.select_for_update().get(pk=aluno.pk)  # serializa por aluno
        if Mensalidade.objects.filter(aluno=aluno, competencia=competencia).exists():
            raise ValidationError({NON_FIELD_ERRORS: MSG_DUPLICADA})
        mensalidade = Mensalidade(
            aluno=aluno, competencia=competencia, valor_total=valor_total,
            data_vencimento=data_vencimento, status=Mensalidade.Status.PENDENTE,
            observacoes=(observacoes or "").strip(),
        )
        mensalidade.full_clean()
        mensalidade.save()
        recalcular_saldo_devedor(aluno)
    return mensalidade


# ------------------------------------------------------------------ US-30347
def atualizar_mensalidade(mensalidade, *, valor_total, data_vencimento, observacoes="", hoje=None):
    """
    US-30347. Paga não edita (CA-MEN-02); o valor não cai abaixo do que já foi
    pago (CA-MEN-03); o saldo devedor do aluno acompanha a diferença.

    O status acompanha o novo vencimento: um vencimento no futuro tira a
    mensalidade de VENCIDO, e um valor igual ao já pago a quita.
    """
    hoje = hoje or timezone.localdate()
    with transaction.atomic():
        travada = Mensalidade.objects.select_for_update().get(pk=mensalidade.pk)
        if travada.status == Mensalidade.Status.PAGO:
            raise ValidationError({NON_FIELD_ERRORS: MSG_PAGA})
        if valor_total is None or valor_total <= 0:
            raise ValidationError({"valor_total": MSG_VALOR})
        if data_vencimento is None:
            raise ValidationError({"data_vencimento": "Informe a data de vencimento."})
        pago = travada.valor_pago
        if valor_total < pago:
            raise ValidationError({"valor_total": MSG_ABAIXO_DO_PAGO})

        travada.valor_total = valor_total
        travada.data_vencimento = data_vencimento
        travada.observacoes = (observacoes or "").strip()
        if valor_total - pago <= 0:
            travada.status = Mensalidade.Status.PAGO
        elif data_vencimento < hoje:
            travada.status = Mensalidade.Status.VENCIDO
        else:
            travada.status = Mensalidade.Status.PENDENTE
        travada.full_clean()
        travada.save()
        recalcular_saldo_devedor(travada.aluno)

    for campo in ("valor_total", "data_vencimento", "observacoes", "status"):
        setattr(mensalidade, campo, getattr(travada, campo))
    return mensalidade


# ------------------------------------------------------------------ US-30345
def consultar_pagamentos(professor, *, inicio=None, fim=None, aluno=None):
    """
    US-30345. Pagamentos do professor, do mais recente para o mais antigo, no
    período (inclusive nas duas pontas) e/ou de um aluno. Devolve (lista, total).
    """
    pagamentos = (
        Pagamento.objects.filter(mensalidade__aluno__professor=professor)
        .select_related("mensalidade", "mensalidade__aluno")
        .order_by("-data_pagamento", "-pk")
    )
    if inicio:
        pagamentos = pagamentos.filter(data_pagamento__gte=inicio)
    if fim:
        pagamentos = pagamentos.filter(data_pagamento__lte=fim)
    if aluno:
        pagamentos = pagamentos.filter(mensalidade__aluno=aluno)
    total = pagamentos.aggregate(total=Sum("valor_pago"))["total"] or ZERO
    return pagamentos, total


# ------------------------------------------------------------------ US-30348
def historico_financeiro(aluno):
    """
    US-30348. Mensalidades (na data de vencimento) e pagamentos (na data do
    pagamento) numa linha do tempo só, com o saldo acumulado em cada linha.
    No mesmo dia a mensalidade vem antes do pagamento, para o saldo nunca
    ficar negativo por causa da ordem.
    """
    eventos = []
    for m in aluno.mensalidades.all():
        eventos.append({
            "data": m.data_vencimento, "ordem": 0, "tipo": "Mensalidade", "mensalidade": m,
            "descricao": f"Mensalidade {m.competencia:%m/%Y}", "debito": m.valor_total, "credito": None,
            "chave": m.pk,
        })
    pagamentos = Pagamento.objects.filter(mensalidade__aluno=aluno).select_related("mensalidade")
    for p in pagamentos:
        eventos.append({
            "data": p.data_pagamento, "ordem": 1, "tipo": "Pagamento", "mensalidade": p.mensalidade,
            "descricao": f"Pagamento ({p.get_forma_pagamento_display()}) — {p.mensalidade.competencia:%m/%Y}",
            "debito": None, "credito": p.valor_pago, "chave": p.pk,
        })
    eventos.sort(key=lambda e: (e["data"], e["ordem"], e["chave"]))

    saldo = ZERO
    for evento in eventos:
        saldo += (evento["debito"] or ZERO) - (evento["credito"] or ZERO)
        evento["saldo"] = saldo
    return eventos, total_em_aberto(aluno)


# ------------------------------------------------------------------ US-30349
def situacao_financeira(aluno, hoje=None):
    """
    US-30349. Em dia: nada em aberto. Pendente: há mensalidade em aberto, mas
    nenhuma vencida há mais de DIAS_TOLERANCIA_INADIMPLENCIA dias. Inadimplente:
    alguma vencida há mais que isso (a mesma regra da tela de inadimplentes).
    """
    hoje = hoje or timezone.localdate()
    limite = hoje - timedelta(days=DIAS_TOLERANCIA_INADIMPLENCIA)
    em_aberto = aluno.mensalidades.exclude(status=Mensalidade.Status.PAGO)
    if not em_aberto.exists():
        situacao = EM_DIA
    elif em_aberto.filter(data_vencimento__lt=limite).exists():
        situacao = INADIMPLENTE
    else:
        situacao = PENDENTE
    return {"situacao": situacao, "total_em_aberto": total_em_aberto(aluno)}


# ------------------------------------------------------------------ US-30351
def pendencias(professor, situacao=None):
    """
    US-30351. Mensalidades PENDENTE e VENCIDO do professor, da que vence antes
    para a que vence depois, e o total a receber (soma dos saldos).
    `situacao` pode restringir a PENDENTE ou a VENCIDO.
    """
    marcar_vencidas(professor)
    base = Mensalidade.objects.filter(aluno__professor=professor).exclude(status=Mensalidade.Status.PAGO)
    if situacao in (Mensalidade.Status.PENDENTE, Mensalidade.Status.VENCIDO):
        base = base.filter(status=situacao)
    itens = com_pago(base.select_related("aluno").order_by("data_vencimento", "pk"))
    total = sum((max(m.saldo_calculado, ZERO) for m in itens), start=ZERO)
    return itens, total
