from datetime import datetime, time, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import Professor
from alunos.models import Aluno

from config.http import dados_do_post
from . import recorrencia, visoes
from .forms import (
    AgendamentoForm,
    CancelarAulaForm,
    DetalhesAulaForm,
    EditarAulaForm,
    FiltroHistoricoForm,
    RecorrenciaForm,
    RegistrarAulaForm,
    RegistrarFaltaForm,
    RemarcarAulaForm,
)
from .models import Aula

HISTORICO_POR_PAGINA = 10


@login_required
def criar_agendamento(request):
    """US-30332 — Criar agendamento de aula."""
    if request.method == "POST":
        form = AgendamentoForm(request.POST, professor=request.user)
        if form.is_valid():
            try:
                aula = form.save()
            except ValidationError:
                pass
            else:
                messages.success(request, "Aula agendada com sucesso.")
                return redirect("agenda:detalhe", pk=aula.pk)
    else:
        form = AgendamentoForm(professor=request.user)

    return render(
        request,
        "agenda/form.html",
        {"form": form, "titulo": "Agendar aula", "botao": "Agendar"},
    )


@login_required
def listar_agenda(request):
    """
    US-30337 — Consultar agenda de aulas (visões diária, semanal e mensal).

    Parâmetros (todos opcionais): visao=dia|semana|mes, data=AAAA-MM-DD,
    status=AGENDADA|REALIZADA|CANCELADA|FALTA. A lógica fica em agenda/visoes.py.
    """
    visao, data, status = visoes.interpretar_parametros(request.GET)
    contexto = visoes.montar_contexto(request.user, visao, data, status)
    return render(request, "agenda/lista.html", contexto)


@login_required
def detalhe_aula(request, pk):
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)
    return render(request, "agenda/detalhe.html", {"aula": aula})


@login_required
def editar_aula(request, pk):
    """
    US-30333 — Definir informações da aula agendada.

    CA-DEF-03: só aulas AGENDADAS são editáveis; para as demais, o professor
    é avisado e devolvido à ficha da aula, sem nenhuma alteração.
    """
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)

    if not aula.pode_editar:
        messages.warning(
            request,
            "Somente aulas com status Agendada podem ser editadas.",
        )
        return redirect("agenda:detalhe", pk=aula.pk)

    if request.method == "POST":
        form = EditarAulaForm(request.POST, instance=aula)
        if form.is_valid():
            form.save()
            messages.success(request, "Informações da aula atualizadas.")
            return redirect("agenda:detalhe", pk=aula.pk)
    else:
        form = EditarAulaForm(instance=aula)

    return render(
        request,
        "agenda/form.html",
        {"form": form, "aula": aula, "titulo": "Editar aula", "botao": "Salvar alterações"},
    )


@login_required
def registrar_aula_realizada(request, pk):
    """US-30338 / Task 31621 — Registrar aula realizada."""
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)

    if aula.status != Aula.Status.AGENDADA:
        messages.warning(request, "Somente aulas agendadas podem ser registradas como realizadas.")
        return redirect("agenda:detalhe", pk=aula.pk)

    if request.method == "POST":
        form = RegistrarAulaForm(request.POST)
        if form.is_valid():
            try:
                aula.registrar_como_realizada(
                    conteudo_trabalhado=form.cleaned_data["conteudo_trabalhado"],
                    observacoes=form.cleaned_data["observacoes"],
                    material_utilizado=form.cleaned_data["material_utilizado"],
                    avaliacao_desempenho=form.cleaned_data["avaliacao_desempenho"],
                    recomendacoes=form.cleaned_data["recomendacoes"],
                )
            except ValidationError as exc:
                for field, errs in exc.message_dict.items():
                    for err in errs:
                        form.add_error(field if field in form.fields else None, err)
            else:
                messages.success(request, "Aula registrada como realizada.")
                return redirect("agenda:detalhe", pk=aula.pk)
    else:
        form = RegistrarAulaForm()

    return render(request, "agenda/registrar.html", {"form": form, "aula": aula})


@login_required
def informar_detalhes(request, pk):
    """
    US-30339 / Task 32582 — Informar detalhes da aula realizada.

    CA-DET-02: disponível apenas para aulas REALIZADA; para as demais, o
    professor é avisado e devolvido à página da aula.
    """
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)

    if aula.status != Aula.Status.REALIZADA:
        messages.warning(
            request,
            "Os detalhes complementares só podem ser informados em aulas realizadas.",
        )
        return redirect("agenda:detalhe", pk=aula.pk)

    if request.method == "POST":
        form = DetalhesAulaForm(request.POST, instance=aula)
        if form.is_valid():
            form.save()
            messages.success(request, "Detalhes da aula salvos.")
            return redirect("agenda:detalhe", pk=aula.pk)
    else:
        form = DetalhesAulaForm(instance=aula)

    return render(request, "agenda/detalhes.html", {"form": form, "aula": aula})


@login_required
def registrar_falta(request, pk):
    """US-30340 / US-30341 — Registrar falta do aluno, com tipo obrigatório."""
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)

    if aula.status != Aula.Status.AGENDADA:
        messages.warning(request, "Somente aulas agendadas podem ter falta registrada.")
        return redirect("agenda:detalhe", pk=aula.pk)

    form = RegistrarFaltaForm(dados_do_post(request))
    if request.method == "POST" and form.is_valid():
        aula.registrar_falta(justificada=form.justificada, observacoes=form.cleaned_data["observacoes"])
        messages.success(request, "Falta registrada.")
        return redirect("agenda:detalhe", pk=aula.pk)
    return render(request, "agenda/registrar_falta.html", {"form": form, "aula": aula})


@login_required
def remarcar_aula(request, pk):
    """US-30335 — Alterar data e horário da aula (com o motivo)."""
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)
    if not aula.pode_editar:
        messages.warning(request, "Somente aulas com status Agendada podem ser remarcadas.")
        return redirect("agenda:detalhe", pk=aula.pk)

    form = RemarcarAulaForm(dados_do_post(request), aula=aula)
    if request.method == "POST" and form.is_valid() and form.salvar():
        messages.success(request, "Aula remarcada.")
        return redirect("agenda:detalhe", pk=aula.pk)
    return render(request, "agenda/remarcar.html", {"form": form, "aula": aula})


@login_required
def cancelar_aula(request, pk):
    """US-30336 — Cancelar aula agendada; avisa antes se o cancelamento será cobrado."""
    aula = get_object_or_404(Aula, pk=pk, professor=request.user)
    if aula.status != Aula.Status.AGENDADA:
        messages.warning(request, "Somente aulas agendadas podem ser canceladas.")
        return redirect("agenda:detalhe", pk=aula.pk)

    form = CancelarAulaForm(dados_do_post(request), aula=aula)
    # O aviso é calculado ANTES de confirmar, com a mesma regra usada ao cancelar.
    fora_do_prazo = aula.cancelamento_fora_do_prazo()
    if request.method == "POST" and form.is_valid() and form.salvar():
        if aula.cobravel:
            messages.warning(request, "Aula cancelada. Cancelamento fora do prazo: a aula será cobrada.")
        else:
            messages.success(request, "Aula cancelada. Dentro do prazo: a aula não será cobrada.")
        return redirect("agenda:detalhe", pk=aula.pk)
    return render(request, "agenda/cancelar.html", {
        "form": form, "aula": aula, "fora_do_prazo": fora_do_prazo,
        "antecedencia": Professor.do_usuario(request.user).antecedencia_minima_cancelamento_horas,
    })


@login_required
def agenda_recorrente(request):
    """US-30334 — Gera aulas semanais para um aluno com contrato vigente."""
    form = RecorrenciaForm(dados_do_post(request), professor=request.user)
    if request.method == "POST" and form.is_valid():
        dados = form.cleaned_data
        try:
            resultado = recorrencia.gerar_agenda_recorrente(
                professor=request.user, aluno=dados["aluno"], dias_semana=dados["dias_semana"],
                horario=dados["horario"], duracao_minutos=dados["duracao_minutos"],
                modalidade=dados["modalidade"], local=dados["local"],
                data_inicial=dados["data_inicial"], data_final=dados["data_final"],
            )
        except ValidationError as erro:
            for campo, mensagens in erro.message_dict.items():
                for mensagem in mensagens:
                    form.add_error(campo if campo in form.fields else None, mensagem)
        else:
            if resultado.criadas:
                messages.success(request, resultado.resumo_criadas)
            if resultado.conflitos:
                messages.warning(request, resultado.resumo_conflitos)
            if resultado.passadas:
                messages.warning(request, resultado.resumo_passadas)
            if resultado.criadas:
                return redirect(visoes.url_agenda("mes", dados["data_inicial"]))
            messages.info(request, "Nenhuma aula foi criada. Ajuste o período ou os horários e tente de novo.")
    return render(request, "agenda/recorrente.html", {"form": form})


@login_required
def historico_aluno(request, aluno_pk):
    """
    US-30342 / US-30343 — Histórico completo do aluno: aulas com desfecho (realizada,
    falta ou cancelada), da mais recente para a mais antiga, 10 por página, com filtros
    de situação e período que a paginação preserva.
    """
    aluno = get_object_or_404(Aluno, pk=aluno_pk, professor=request.user)
    form = FiltroHistoricoForm(request.GET or None)
    aulas = aluno.aulas.filter(
        status__in=[Aula.Status.REALIZADA, Aula.Status.FALTA, Aula.Status.CANCELADA]
    ).order_by("-data_hora_inicio", "-pk")

    if form.is_bound:
        form.is_valid()
        dados = form.cleaned_data
        if dados.get("situacao"):
            aulas = aulas.filter(status=dados["situacao"])
        if not form.errors.get("de") and not form.errors.get("ate"):  # período inválido: não filtra por data
            if dados.get("de"):
                aulas = aulas.filter(
                    data_hora_inicio__gte=timezone.make_aware(datetime.combine(dados["de"], time.min)))
            if dados.get("ate"):
                aulas = aulas.filter(data_hora_inicio__lt=timezone.make_aware(
                    datetime.combine(dados["ate"] + timedelta(days=1), time.min)))

    pagina = Paginator(aulas, HISTORICO_POR_PAGINA).get_page(request.GET.get("page"))
    parametros = request.GET.copy()
    parametros.pop("page", None)
    return render(request, "agenda/historico.html", {
        "aluno": aluno, "form": form, "pagina": pagina, "total": pagina.paginator.count,
        "filtros": urlencode(parametros, doseq=True),
    })
