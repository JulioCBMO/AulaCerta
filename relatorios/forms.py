from django import forms

from alunos.models import Aluno

from .servicos import LIMITE_MESES


def _estilizar(form):
    for campo in form.fields.values():
        campo.widget.attrs.setdefault("class", "form-select" if isinstance(campo.widget, forms.Select) else "form-control")


class FiltroAlunosForm(forms.Form):
    """US-30352 — Situação do aluno."""

    situacao = forms.ChoiceField(
        label="Situação", required=False, choices=[("", "Todos")] + list(Aluno.Situacao.choices),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)


class FiltroPeriodoForm(forms.Form):
    """US-30353 — Período das aulas realizadas (datas inclusivas)."""

    de = forms.DateField(
        label="De", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"invalid": "Informe uma data inicial válida."},
    )
    ate = forms.DateField(
        label="Até", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"invalid": "Informe uma data final válida."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)

    def clean(self):
        dados = super().clean()
        if dados.get("de") and dados.get("ate") and dados["de"] > dados["ate"]:
            self.add_error("ate", "A data final não pode ser anterior à data inicial.")
        return dados


class FiltroCompetenciasForm(forms.Form):
    """US-30354 — Meses (AAAA-MM) do relatório financeiro."""

    de = forms.DateField(
        label="De (mês)", required=False, input_formats=["%Y-%m"],
        widget=forms.DateInput(attrs={"type": "month"}, format="%Y-%m"),
        error_messages={"invalid": "Informe um mês inicial válido."},
    )
    ate = forms.DateField(
        label="Até (mês)", required=False, input_formats=["%Y-%m"],
        widget=forms.DateInput(attrs={"type": "month"}, format="%Y-%m"),
        error_messages={"invalid": "Informe um mês final válido."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)

    def clean(self):
        dados = super().clean()
        de, ate = dados.get("de"), dados.get("ate")
        if de and ate:
            if de > ate:
                self.add_error("ate", "O mês final não pode ser anterior ao mês inicial.")
            elif (ate.year - de.year) * 12 + ate.month - de.month + 1 > LIMITE_MESES:
                self.add_error("ate", f"O período pode ter no máximo {LIMITE_MESES} meses.")
        return dados
