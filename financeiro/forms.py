from decimal import Decimal

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.utils import timezone

from alunos.models import Aluno

from . import servicos
from .models import Mensalidade, Pagamento


class PagamentoForm(forms.Form):
    """US-30344 / Task 31622 — Registrar pagamento do aluno (CA-PAG-01)."""

    valor_pago = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=0.01,
        label="Valor recebido (R$)",
        error_messages={"min_value": "Valor inválido: o valor pago deve ser maior que zero."},
    )
    forma_pagamento = forms.ChoiceField(choices=Pagamento.FormaPagamento.choices)
    data_pagamento = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}), required=False
    )
    observacoes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


# ---------------------------------------------------------------- Sprint 3
def _estilizar(form):
    for campo in form.fields.values():
        campo.widget.attrs.setdefault(
            "class", "form-select" if isinstance(campo.widget, forms.Select) else "form-control"
        )


def _data_field(label, **extra):
    return forms.DateField(
        label=label, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"required": f"Informe a data ({label.lower()}).", "invalid": "Informe uma data válida."},
        **extra,
    )


def _valor_field(label="Valor (R$)"):
    return forms.DecimalField(
        label=label, max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
        error_messages={
            "min_value": servicos.MSG_VALOR, "required": "Informe o valor.", "invalid": "Informe um valor válido.",
        },
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
    )


class _FormularioDeServico(forms.Form):
    """Valida os campos; a regra de negócio é do serviço, e o erro dele volta para a tela."""

    def _aplicar(self, funcao, **argumentos):
        try:
            return funcao(**argumentos)
        except ValidationError as erro:
            for campo, mensagens in erro.message_dict.items():
                alvo = campo if campo in self.fields else None
                for mensagem in mensagens:
                    self.add_error(alvo if campo != NON_FIELD_ERRORS else None, mensagem)
            return None


class NovaMensalidadeForm(_FormularioDeServico):
    """US-30346 — Lançar mensalidade, já sugerindo o valor do contrato e o vencimento das preferências."""

    competencia = _data_field("Competência (qualquer dia do mês)")
    valor_total = _valor_field("Valor (R$)")
    data_vencimento = _data_field("Vencimento")
    observacoes = forms.CharField(label="Observações", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, aluno, usuario, competencia=None, **kwargs):
        self.aluno = aluno
        super().__init__(*args, **kwargs)
        competencia = servicos.primeiro_dia_do_mes(competencia or timezone.localdate())
        self.fields["competencia"].initial = competencia
        self.fields["valor_total"].initial = servicos.valor_sugerido(aluno)
        self.fields["data_vencimento"].initial = servicos.vencimento_sugerido(usuario, competencia)
        _estilizar(self)

    def salvar(self):
        return self._aplicar(servicos.criar_mensalidade, aluno=self.aluno, **self.cleaned_data)


class EditarMensalidadeForm(_FormularioDeServico):
    """US-30347 — Atualizar valor, vencimento e observações (a competência não muda)."""

    valor_total = _valor_field("Valor (R$)")
    data_vencimento = _data_field("Vencimento")
    observacoes = forms.CharField(label="Observações", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, mensalidade, **kwargs):
        self.mensalidade = mensalidade
        super().__init__(*args, **kwargs)
        self.fields["valor_total"].initial = mensalidade.valor_total
        self.fields["data_vencimento"].initial = mensalidade.data_vencimento
        self.fields["observacoes"].initial = mensalidade.observacoes
        _estilizar(self)

    def salvar(self):
        return self._aplicar(servicos.atualizar_mensalidade, mensalidade=self.mensalidade, **self.cleaned_data)


class FiltroPagamentosForm(forms.Form):
    """US-30345 — Período e aluno (opcionais) da consulta de pagamentos."""

    de = forms.DateField(
        label="De", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"invalid": "Informe uma data inicial válida."},
    )
    ate = forms.DateField(
        label="Até", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"invalid": "Informe uma data final válida."},
    )
    aluno = forms.ModelChoiceField(
        label="Aluno", required=False, queryset=Aluno.objects.none(), empty_label="Todos",
        error_messages={"invalid_choice": "Aluno inválido."},
    )

    def __init__(self, *args, professor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["aluno"].queryset = Aluno.objects.filter(professor=professor).order_by("nome")
        _estilizar(self)

    def clean(self):
        dados = super().clean()
        if dados.get("de") and dados.get("ate") and dados["de"] > dados["ate"]:
            self.add_error("ate", "A data final não pode ser anterior à data inicial.")
        return dados


class FiltroPendenciasForm(forms.Form):
    """US-30351 — Situação das pendências: todas, só no prazo ou só vencidas."""

    SITUACOES = [
        ("", "Todas"), (Mensalidade.Status.PENDENTE, "Pendente"), (Mensalidade.Status.VENCIDO, "Vencida"),
    ]
    situacao = forms.ChoiceField(label="Situação", choices=SITUACOES, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)
