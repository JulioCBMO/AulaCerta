from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from alunos.models import Aluno

from config.http import dados_do_post
from . import servicos
from .forms import EncerrarContratoForm, NovoContratoForm, RenovarContratoForm
from .models import Contrato


def _contrato_do_professor(request, pk):
    """Isolamento (CA-CON-05): contrato de aluno de outro professor é 404."""
    return get_object_or_404(Contrato.objects.select_related("aluno"), pk=pk, aluno__professor=request.user)


@login_required
def criar(request, aluno_pk):
    """US-30327 — Novo contrato."""
    aluno = get_object_or_404(Aluno, pk=aluno_pk, professor=request.user)
    form = NovoContratoForm(dados_do_post(request), aluno=aluno)
    if request.method == "POST" and form.is_valid():
        contrato = form.salvar()
        if contrato is not None:
            messages.success(request, "Contrato criado.")
            return redirect("contratos:detalhe", pk=contrato.pk)
    vigente = aluno.contratos.filter(situacao=Contrato.Situacao.VIGENTE).first()
    return render(request, "contratos/form.html", {
        "form": form, "aluno": aluno, "titulo": "Novo contrato", "botao": "Criar contrato",
        "vigente": vigente,
    })


@login_required
def detalhe(request, pk):
    """US-30329 — Modalidade, valor, carga, início, situação e histórico de vigências."""
    contrato = _contrato_do_professor(request, pk)
    aulas_afetadas = [] if contrato.vigente else list(servicos.aulas_agendadas_apos_o_fim(contrato))
    return render(request, "contratos/detalhe.html", {
        "contrato": contrato, "vigencias": contrato.vigencias.all(), "aulas_afetadas": aulas_afetadas,
    })


@login_required
def renovar(request, pk):
    """US-30330 — Renovar contrato."""
    contrato = _contrato_do_professor(request, pk)
    if not contrato.vigente:
        messages.warning(request, "Só é possível renovar um contrato vigente.")
        return redirect("contratos:detalhe", pk=contrato.pk)
    form = RenovarContratoForm(dados_do_post(request), contrato=contrato)
    if request.method == "POST" and form.is_valid():
        if form.salvar() is not None:
            messages.success(request, "Contrato renovado.")
            return redirect("contratos:detalhe", pk=contrato.pk)
    return render(request, "contratos/form.html", {
        "form": form, "aluno": contrato.aluno, "contrato": contrato,
        "titulo": "Renovar contrato", "botao": "Renovar",
    })


@login_required
def encerrar(request, pk):
    """US-30331 — Encerrar contrato; mostra as aulas agendadas depois do encerramento."""
    contrato = _contrato_do_professor(request, pk)
    if not contrato.vigente:
        messages.warning(request, "Este contrato já está encerrado.")
        return redirect("contratos:detalhe", pk=contrato.pk)
    form = EncerrarContratoForm(dados_do_post(request), contrato=contrato)
    if request.method == "POST" and form.is_valid():
        if form.salvar() is not None:
            messages.success(request, "Contrato encerrado.")
            return redirect("contratos:detalhe", pk=contrato.pk)
    return render(request, "contratos/form.html", {
        "form": form, "aluno": contrato.aluno, "contrato": contrato,
        "titulo": "Encerrar contrato", "botao": "Encerrar contrato", "perigo": True,
    })
