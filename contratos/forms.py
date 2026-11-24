from decimal import Decimal

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.utils import timezone

from . import servicos
from .models import MSG_VALOR, Contrato


def _estilizar(form):
    for campo in form.fields.values():
        campo.widget.attrs.setdefault("class", "form-select" if isinstance(campo.widget, forms.Select) else "form-control")


def _valor_field(label="Valor (R$)"):
    return forms.DecimalField(
        label=label, max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
        error_messages={"min_value": MSG_VALOR, "required": "Informe o valor.", "invalid": "Informe um valor válido."},
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
    )


def _data_field(label, initial=None):
    return forms.DateField(
        label=label, initial=initial or timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"required": f"Informe a data ({label.lower()}).", "invalid": "Informe uma data válida."},
    )


class _FormularioDeServico(forms.Form):
    """Base: valida os campos; a regra de negócio é aplicada por um serviço, e o erro dele volta para a tela."""

    def _aplicar(self, funcao, **argumentos):
        try:
            return funcao(**argumentos)
        except ValidationError as erro:
            for campo, mensagens in erro.message_dict.items():
                alvo = campo if campo in self.fields else None
                for mensagem in mensagens:
                    self.add_error(alvo if campo != NON_FIELD_ERRORS else None, mensagem)
            return None


class NovoContratoForm(_FormularioDeServico):
    """US-30327 — Novo contrato a partir da ficha do aluno."""

    modalidade = forms.ChoiceField(label="Modalidade de cobrança", choices=Contrato.Modalidade.choices)
    valor = _valor_field("Valor acordado (R$)")
    carga_horaria_semanal = forms.DecimalField(
        label="Carga horária semanal (horas)", max_digits=4, decimal_places=1,
        min_value=Decimal("0.1"), max_value=Decimal("168"),
        error_messages={
            "min_value": "A carga horária deve ser maior que zero.",
            "max_value": "A carga horária semanal não pode passar de 168 horas.",
            "required": "Informe a carga horária semanal.", "invalid": "Informe a carga horária em horas.",
        },
        widget=forms.NumberInput(attrs={"step": "0.5", "min": "0.5"}),
    )
    data_inicio = _data_field("Início")

    def __init__(self, *args, aluno, **kwargs):
        self.aluno = aluno
        super().__init__(*args, **kwargs)
        _estilizar(self)

    def salvar(self):
        return self._aplicar(servicos.criar_contrato, aluno=self.aluno, **self.cleaned_data)


class RenovarContratoForm(_FormularioDeServico):
    """US-30330 — Renovar contrato com novo valor a partir de uma data."""

    valor = _valor_field("Novo valor (R$)")
    data_inicio = _data_field("Início da nova vigência")

    def __init__(self, *args, contrato, **kwargs):
        self.contrato = contrato
        super().__init__(*args, **kwargs)
        _estilizar(self)
        if not self.is_bound:
            self.initial.setdefault("valor", contrato.valor_atual)

    def salvar(self):
        return self._aplicar(servicos.renovar_contrato, contrato=self.contrato, **self.cleaned_data)


class EncerrarContratoForm(_FormularioDeServico):
    """US-30331 — Encerrar o contrato com data e motivo obrigatório."""

    data_fim = _data_field("Data de encerramento")
    motivo_encerramento = forms.CharField(
        label="Motivo do encerramento", max_length=255, strip=True,
        error_messages={"required": servicos.MSG_MOTIVO},
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, contrato, **kwargs):
        self.contrato = contrato
        super().__init__(*args, **kwargs)
        _estilizar(self)

    def salvar(self):
        return self._aplicar(
            servicos.encerrar_contrato, contrato=self.contrato,
            data_fim=self.cleaned_data["data_fim"], motivo=self.cleaned_data["motivo_encerramento"],
        )
