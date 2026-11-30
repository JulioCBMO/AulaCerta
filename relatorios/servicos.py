"""Consultas dos relatórios (Épico E). Só leitura."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Prefetch, Sum
from django.utils import timezone

from agenda.models import Aula
from alunos.models import Aluno
from contratos.models import Contrato
from dashboard.models import IndicadorFinanceiro
from financeiro.models import Mensalidade
from financeiro.servicos import com_pago

ZERO = Decimal("0.00")
LIMITE_MESES = 36


# ------------------------------------------------------------------ alunos
def relatorio_alunos(professor, situacao=None):
    """US-30352. Alunos do professor (por nome), com disciplina, série e contrato vigente."""
    alunos = Aluno.objects.filter(professor=professor).order_by("nome", "pk")
    if situacao in (Aluno.Situacao.ATIVO, Aluno.Situacao.INATIVO):
        alunos = alunos.filter(situacao=situacao)
    alunos = alunos.prefetch_related(
        Prefetch("contratos", queryset=Contrato.objects.filter(situacao=Contrato.Situacao.VIGENTE), to_attr="vigentes")
    )
    linhas = []
    for aluno in alunos:
        contrato = aluno.vigentes[0] if aluno.vigentes else None
        linhas.append({
            "aluno": aluno, "nome": aluno.nome, "disciplina": aluno.disciplina, "serie": aluno.serie_nivel,
            "situacao": aluno.get_situacao_display(),
            "modalidade": contrato.get_modalidade_display() if contrato else "",
            "valor": contrato.valor_atual if contrato else None,
            "contrato": contrato,
        })
    return linhas


# ------------------------------------------------------------------ aulas
def formatar_horas(minutos):
    horas, resto = divmod(int(minutos or 0), 60)
    return f"{horas}h{resto:02d}" if resto else f"{horas}h"


def relatorio_aulas(professor, de, ate):
    """
    US-30353. Aulas REALIZADAS no período (inclusive nas duas pontas, no fuso local),
    por aluno: quantidade e horas. Devolve (linhas, totais).
    """
    inicio = timezone.make_aware(datetime.combine(de, time.min))
    fim = timezone.make_aware(datetime.combine(ate + timedelta(days=1), time.min))
    agregado = (
        Aula.objects.filter(
            professor=professor, status=Aula.Status.REALIZADA,
            data_hora_inicio__gte=inicio, data_hora_inicio__lt=fim,
        )
        .values("aluno_id", "aluno__nome")
        .annotate(total_aulas=Count("id"), minutos=Sum("duracao_minutos"))
        .order_by("aluno__nome", "aluno_id")
    )
    linhas = []
    for item in agregado:
        minutos = item["minutos"] or 0
        linhas.append({
            "aluno_id": item["aluno_id"], "nome": item["aluno__nome"], "aulas": item["total_aulas"],
            "minutos": minutos, "horas": (Decimal(minutos) / 60).quantize(Decimal("0.01")),
            "horas_texto": formatar_horas(minutos),
        })
    total_minutos = sum(l["minutos"] for l in linhas)
    totais = {
        "aulas": sum(l["aulas"] for l in linhas), "minutos": total_minutos,
        "horas": (Decimal(total_minutos) / 60).quantize(Decimal("0.01")), "horas_texto": formatar_horas(total_minutos),
    }
    return linhas, totais


# ------------------------------------------------------------------ financeiro
def meses_entre(inicio, fim):
    meses, atual = [], inicio.replace(day=1)
    while atual <= fim:
        meses.append(atual)
        atual = (atual + timedelta(days=32)).replace(day=1)
    return meses


def relatorio_financeiro(professor, inicio, fim, hoje=None):
    """
    US-30354. Para cada mês: faturado, recebido, em aberto (da view de indicadores, os mesmos
    números do painel) e em atraso (saldo das não pagas com vencimento já passado).
    Meses sem movimento aparecem zerados. Devolve (linhas, totais).
    """
    hoje = hoje or timezone.localdate()
    do_painel = {
        i.competencia: i
        for i in IndicadorFinanceiro.objects.filter(professor_id=professor.pk, competencia__gte=inicio, competencia__lte=fim)
    }
    atraso = {}
    vencidas = com_pago(
        Mensalidade.objects.filter(
            aluno__professor=professor, competencia__gte=inicio, competencia__lte=fim, data_vencimento__lt=hoje,
        ).exclude(status=Mensalidade.Status.PAGO)
    )
    for m in vencidas:
        atraso[m.competencia] = atraso.get(m.competencia, ZERO) + max(m.saldo_calculado, ZERO)

    linhas = []
    for mes in meses_entre(inicio, fim):
        indicador = do_painel.get(mes)
        linhas.append({
            "competencia": mes,
            "faturado": indicador.faturamento_gerado if indicador else ZERO,
            "recebido": indicador.valor_total_pago if indicador else ZERO,
            "em_aberto": indicador.valor_pendente if indicador else ZERO,
            "em_atraso": atraso.get(mes, ZERO),
        })
        linha = linhas[-1]
        linha["barras"] = [
            ("Faturado", linha["faturado"], "bg-primary"),
            ("Recebido", linha["recebido"], "bg-success"),
            ("Em aberto", linha["em_aberto"], "bg-warning"),
        ]
    totais = {c: sum((l[c] for l in linhas), start=ZERO) for c in ("faturado", "recebido", "em_aberto", "em_atraso")}
    totais["maximo"] = max((max(l["faturado"], l["recebido"], l["em_aberto"]) for l in linhas), default=ZERO)
    return linhas, totais


def detalhe_financeiro_por_aluno(professor, competencia, hoje=None):
    """US-30354. O mesmo mês aberto por aluno. Devolve (linhas, totais)."""
    hoje = hoje or timezone.localdate()
    mensalidades = com_pago(
        Mensalidade.objects.filter(aluno__professor=professor, competencia=competencia.replace(day=1))
        .select_related("aluno").order_by("aluno__nome", "pk")
    )
    por_aluno = {}
    for m in mensalidades:
        linha = por_aluno.setdefault(
            m.aluno_id,
            {"aluno": m.aluno, "faturado": ZERO, "recebido": ZERO, "em_aberto": ZERO, "em_atraso": ZERO},
        )
        saldo = max(m.saldo_calculado, ZERO)
        linha["faturado"] += m.valor_total
        linha["recebido"] += m.pago_total
        linha["em_aberto"] += saldo
        if m.status != Mensalidade.Status.PAGO and m.data_vencimento < hoje:
            linha["em_atraso"] += saldo
    linhas = list(por_aluno.values())
    totais = {c: sum((l[c] for l in linhas), start=ZERO) for c in ("faturado", "recebido", "em_aberto", "em_atraso")}
    return linhas, totais
