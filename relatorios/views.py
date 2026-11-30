from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone

from . import servicos
from .csv_export import resposta_csv
from .forms import FiltroAlunosForm, FiltroCompetenciasForm, FiltroPeriodoForm


def _quer_csv(request):
    return request.GET.get("formato") == "csv"


def _link_csv(request):
    """O mesmo endereço, com os mesmos filtros, pedindo o CSV."""
    parametros = request.GET.copy()
    parametros["formato"] = "csv"
    return f"{request.path}?{urlencode(parametros, doseq=True)}"


def _fim_do_mes(dia):
    return (dia.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def _periodo(form, padrao_de, padrao_ate):
    """Datas do formulário; o que faltar (ou estiver inválido) cai no padrão. Nunca fica de > ate."""
    de, ate = padrao_de, padrao_ate
    if form.is_bound and form.is_valid():
        de = form.cleaned_data.get("de") or de
        ate = form.cleaned_data.get("ate") or ate
    return de, max(ate, de)


@login_required
def alunos(request):
    """US-30352 — Alunos cadastrados, com filtro de situação e exportação CSV."""
    form = FiltroAlunosForm(request.GET or None)
    situacao = None
    if form.is_bound and form.is_valid():
        situacao = form.cleaned_data["situacao"] or None
    linhas = servicos.relatorio_alunos(request.user, situacao)
    if _quer_csv(request):
        return resposta_csv(
            "relatorio-alunos.csv",
            ["Nome", "Disciplina", "Série/nível", "Situação", "Modalidade do contrato", "Valor do contrato (R$)"],
            [[l["nome"], l["disciplina"], l["serie"], l["situacao"], l["modalidade"], l["valor"]] for l in linhas],
        )
    return render(request, "relatorios/alunos.html", {
        "form": form, "linhas": linhas, "csv_url": _link_csv(request), "aba": "alunos",
    })


@login_required
def aulas(request):
    """US-30353 — Aulas e horas por aluno no período (padrão: o mês atual), com exportação CSV."""
    hoje = timezone.localdate()
    form = FiltroPeriodoForm(request.GET or None)
    de, ate = _periodo(form, hoje.replace(day=1), _fim_do_mes(hoje))
    linhas, totais = servicos.relatorio_aulas(request.user, de, ate)
    if _quer_csv(request):
        corpo = [[l["nome"], l["aulas"], l["horas"]] for l in linhas]
        corpo.append(["Total", totais["aulas"], totais["horas"]])
        return resposta_csv(f"relatorio-aulas-{de:%Y%m%d}-{ate:%Y%m%d}.csv", ["Aluno", "Aulas realizadas", "Horas"], corpo)
    return render(request, "relatorios/aulas.html", {
        "form": form, "linhas": linhas, "totais": totais, "de": de, "ate": ate,
        "csv_url": _link_csv(request), "aba": "aulas",
    })


@login_required
def financeiro(request):
    """US-30354 — Faturado, recebido, em aberto e em atraso por mês (padrão: últimos 3 meses)."""
    mes_atual = timezone.localdate().replace(day=1)
    form = FiltroCompetenciasForm(request.GET or None)
    indice = mes_atual.year * 12 + mes_atual.month - 1 - 2  # dois meses antes: três meses com o atual
    padrao_de = date(indice // 12, indice % 12 + 1, 1)
    de, ate = _periodo(form, padrao_de, mes_atual)
    linhas, totais = servicos.relatorio_financeiro(request.user, de, ate)
    if _quer_csv(request):
        corpo = [[f"{l['competencia']:%m/%Y}", l["faturado"], l["recebido"], l["em_aberto"], l["em_atraso"]] for l in linhas]
        corpo.append(["Total", totais["faturado"], totais["recebido"], totais["em_aberto"], totais["em_atraso"]])
        return resposta_csv(
            f"relatorio-financeiro-{de:%Y%m}-{ate:%Y%m}.csv",
            ["Competência", "Faturado (R$)", "Recebido (R$)", "Em aberto (R$)", "Em atraso (R$)"], corpo,
        )
    return render(request, "relatorios/financeiro.html", {
        "form": form, "linhas": linhas, "totais": totais, "de": de, "ate": ate,
        "csv_url": _link_csv(request), "aba": "financeiro",
    })


@login_required
def financeiro_detalhe(request, ano, mes):
    """US-30354 — Um mês do relatório financeiro aberto por aluno."""
    try:
        competencia = date(ano, mes, 1)
    except ValueError:
        raise Http404("Competência inválida.")
    linhas, totais = servicos.detalhe_financeiro_por_aluno(request.user, competencia)
    if _quer_csv(request):
        corpo = [[l["aluno"].nome, l["faturado"], l["recebido"], l["em_aberto"], l["em_atraso"]] for l in linhas]
        corpo.append(["Total", totais["faturado"], totais["recebido"], totais["em_aberto"], totais["em_atraso"]])
        return resposta_csv(
            f"relatorio-financeiro-{competencia:%Y-%m}-por-aluno.csv",
            ["Aluno", "Faturado (R$)", "Recebido (R$)", "Em aberto (R$)", "Em atraso (R$)"], corpo,
        )
    return render(request, "relatorios/financeiro_detalhe.html", {
        "competencia": competencia, "linhas": linhas, "totais": totais,
        "csv_url": _link_csv(request), "aba": "financeiro",
    })
