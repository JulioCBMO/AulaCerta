from datetime import timedelta

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from alunos.models import Aluno
from config.http import dados_do_post

from . import servicos
from .forms import (
    EditarMensalidadeForm, FiltroPagamentosForm, FiltroPendenciasForm, NovaMensalidadeForm, PagamentoForm,
)
from .models import Mensalidade, Pagamento
from .servicos import DIAS_TOLERANCIA_INADIMPLENCIA  # noqa: F401  (continua importável daqui)


@login_required
def listar_mensalidades(request):
    """Mensalidades do professor; as que passaram do vencimento já aparecem como Vencida (US-30346)."""
    servicos.marcar_vencidas(request.user)
    mensalidades = Mensalidade.objects.filter(aluno__professor=request.user).select_related("aluno")
    return render(request, "financeiro/lista_mensalidades.html", {"mensalidades": mensalidades})


@login_required
def registrar_pagamento(request, mensalidade_id):
    """
    US-30344 / Task 31622 — Registrar pagamento do aluno.

    Cenário: Erro em valor inválido — tratado pela validação do form
    (min_value) e pelo ValidationError do model (defesa em profundidade).
    """
    mensalidade = get_object_or_404(
        Mensalidade, pk=mensalidade_id, aluno__professor=request.user
    )

    if request.method == "POST":
        form = PagamentoForm(request.POST)
        if form.is_valid():
            try:
                Pagamento.registrar(
                    mensalidade=mensalidade,
                    valor_pago=form.cleaned_data["valor_pago"],
                    forma_pagamento=form.cleaned_data["forma_pagamento"],
                    data_pagamento=form.cleaned_data.get("data_pagamento"),
                    observacoes=form.cleaned_data.get("observacoes", ""),
                )
            except ValidationError as exc:
                for field, errs in exc.message_dict.items():
                    for err in errs:
                        form.add_error(None, err)
            else:
                messages.success(request, "Pagamento registrado com sucesso.")
                return redirect("financeiro:mensalidades")
    else:
        form = PagamentoForm(initial={"valor_pago": mensalidade.saldo})

    return render(
        request,
        "financeiro/registrar_pagamento.html",
        {"form": form, "mensalidade": mensalidade},
    )


@login_required
def identificar_inadimplentes(request):
    """
    US-30350 / Task 31623 — Identificar alunos inadimplentes.

    CA-INA-01: registros onde data_vencimento < hoje - 5 dias e
               status_pagamento != 'PAGO'.
    CA-INA-02: agregação de débitos pendentes por aluno.
    """
    limite = timezone.localdate() - timedelta(days=DIAS_TOLERANCIA_INADIMPLENCIA)

    # Valor não numérico ou negativo é ignorado (antes gerava erro 500).
    filtro_dias = request.GET.get("min_dias", "").strip()
    if not filtro_dias.isdigit():
        filtro_dias = ""

    mensalidades_vencidas = (
        Mensalidade.objects.filter(
            aluno__professor=request.user,
            data_vencimento__lt=limite,
        )
        .exclude(status=Mensalidade.Status.PAGO)
        .select_related("aluno")
    )

    agregados = {}
    for mensalidade in mensalidades_vencidas:
        dias = mensalidade.dias_em_atraso()
        if filtro_dias and dias < int(filtro_dias):
            continue
        registro = agregados.setdefault(
            mensalidade.aluno_id,
            {"aluno": mensalidade.aluno, "total_em_atraso": 0, "max_dias_atraso": 0},
        )
        registro["total_em_atraso"] += mensalidade.saldo
        registro["max_dias_atraso"] = max(registro["max_dias_atraso"], dias)

    inadimplentes = sorted(
        agregados.values(), key=lambda item: item["max_dias_atraso"], reverse=True
    )

    return render(
        request,
        "financeiro/inadimplentes.html",
        {"inadimplentes": inadimplentes, "filtro_dias": filtro_dias},
    )


def _competencia_da_url(valor):
    """`?competencia=AAAA-MM` (ou AAAA-MM-DD) para pré-preencher o lançamento; inválido é ignorado."""
    try:
        partes = [int(p) for p in (valor or "").split("-")]
        return date(partes[0], partes[1], 1)
    except (ValueError, IndexError):
        return None


@login_required
def nova_mensalidade(request, aluno_pk=None):
    """
    US-30346 — Lançar mensalidade. Sem aluno na URL, pede para escolher o aluno;
    com aluno, o formulário já traz o valor do contrato vigente e o vencimento
    das preferências do professor.
    """
    if aluno_pk is None:
        alunos = Aluno.objects.filter(professor=request.user).order_by("nome")
        return render(request, "financeiro/escolher_aluno.html", {"alunos": alunos})

    aluno = get_object_or_404(Aluno, pk=aluno_pk, professor=request.user)
    form = NovaMensalidadeForm(
        dados_do_post(request), aluno=aluno, usuario=request.user,
        competencia=_competencia_da_url(request.GET.get("competencia")),
    )
    if request.method == "POST" and form.is_valid():
        if form.salvar() is not None:
            messages.success(request, "Mensalidade lançada.")
            return redirect("financeiro:mensalidades")
    return render(request, "financeiro/form_mensalidade.html", {
        "form": form, "aluno": aluno, "titulo": "Nova mensalidade", "botao": "Lançar mensalidade",
        "valor_sugerido": servicos.valor_sugerido(aluno),
    })


@login_required
def editar_mensalidade(request, mensalidade_id):
    """US-30347 — Atualizar valor, vencimento e observações de uma mensalidade em aberto."""
    mensalidade = get_object_or_404(
        Mensalidade.objects.select_related("aluno"), pk=mensalidade_id, aluno__professor=request.user
    )
    if mensalidade.status == Mensalidade.Status.PAGO:
        messages.warning(request, servicos.MSG_PAGA)
        return redirect("financeiro:mensalidades")
    form = EditarMensalidadeForm(dados_do_post(request), mensalidade=mensalidade)
    if request.method == "POST" and form.is_valid():
        if form.salvar() is not None:
            messages.success(request, "Mensalidade atualizada.")
            return redirect("financeiro:mensalidades")
    return render(request, "financeiro/form_mensalidade.html", {
        "form": form, "aluno": mensalidade.aluno, "mensalidade": mensalidade,
        "titulo": "Editar mensalidade", "botao": "Salvar alterações",
    })


@login_required
def pagamentos(request):
    """US-30345 — Pagamentos recebidos, com filtro de período e aluno e o total da seleção."""
    form = FiltroPagamentosForm(request.GET or None, professor=request.user)
    inicio = fim = aluno = None
    if form.is_bound:
        form.is_valid()
        dados = form.cleaned_data
        aluno = dados.get("aluno")
        if not form.errors.get("de") and not form.errors.get("ate"):  # período inválido: não filtra por data
            inicio, fim = dados.get("de"), dados.get("ate")
    lista, total = servicos.consultar_pagamentos(request.user, inicio=inicio, fim=fim, aluno=aluno)
    return render(request, "financeiro/pagamentos.html", {"form": form, "pagamentos": lista, "total": total})


@login_required
def historico_financeiro(request, aluno_pk):
    """US-30348 — Mensalidades e pagamentos do aluno em ordem de data, com o saldo em aberto ao final."""
    aluno = get_object_or_404(Aluno, pk=aluno_pk, professor=request.user)
    servicos.marcar_vencidas(request.user)
    eventos, saldo_final = servicos.historico_financeiro(aluno)
    return render(request, "financeiro/historico.html", {"aluno": aluno, "eventos": eventos, "saldo_final": saldo_final})


@login_required
def pendencias(request):
    """US-30351 — O que falta receber (no prazo e vencidas), filtrável por situação, com o total."""
    form = FiltroPendenciasForm(request.GET or None)
    situacao = None
    if form.is_bound and form.is_valid():
        situacao = form.cleaned_data["situacao"] or None
    itens, total = servicos.pendencias(request.user, situacao)
    return render(request, "financeiro/pendencias.html", {"form": form, "itens": itens, "total": total})
