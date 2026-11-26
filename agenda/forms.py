from datetime import timedelta

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.utils import timezone

from alunos.models import Aluno

from .models import Aula


class AgendamentoForm(forms.ModelForm):
    """US-30332 / Task 31620 — Criar agendamento de aula."""

    duracao_minutos = forms.IntegerField(
        label="Duração (min)",
        min_value=1,
        initial=60,
        widget=forms.NumberInput(attrs={"min": 1, "step": 5}),
    )

    class Meta:
        model = Aula
        fields = ["aluno", "data_hora_inicio", "duracao_minutos", "modalidade", "local"]
        widgets = {
            "data_hora_inicio": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
        }

    def __init__(self, *args, professor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._professor = professor
        self.fields["aluno"].queryset = Aluno.objects.filter(
            professor=professor, situacao=Aluno.Situacao.ATIVO
        )
        self.fields["data_hora_inicio"].input_formats = ["%Y-%m-%dT%H:%M"]
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def save(self, commit=True):
        aula = super().save(commit=False)
        aula.professor = self._professor
        try:
            aula.full_clean()
        except ValidationError as exc:
            for field, errs in exc.message_dict.items():
                for err in errs:
                    self.add_error(field if field in self.fields else None, err)
            raise
        if commit:
            aula.save()
        return aula


class EditarAulaForm(forms.ModelForm):
    """
    US-30333 — Definir informações da aula agendada.

    Edita horário, duração, modalidade e local de uma aula ainda AGENDADA
    (CA-DEF-01). As regras de conflito de horário (CA-DEF-02) e de
    bloqueio para aulas já realizadas/canceladas/com falta (CA-DEF-03)
    vivem em Aula.clean(), que o ModelForm executa na validação — assim
    a mesma regra vale para o formulário, o admin e qualquer outro caminho.
    O aluno não é editável aqui (trocar o aluno seria outra aula).
    """

    duracao_minutos = forms.IntegerField(
        label="Duração (min)",
        min_value=1,
        initial=60,
        widget=forms.NumberInput(attrs={"min": 1, "step": 5}),
    )

    class Meta:
        model = Aula
        fields = ["data_hora_inicio", "duracao_minutos", "modalidade", "local"]
        widgets = {
            "data_hora_inicio": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["data_hora_inicio"].input_formats = ["%Y-%m-%dT%H:%M"]
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
        self.fields["modalidade"].widget.attrs["class"] = "form-select"


    def save(self, commit=True):
        """Se o horário mudou, guarda o horário anterior como data original (US-30335)."""
        aula = super().save(commit=False)
        anterior = self.initial.get("data_hora_inicio")
        if (
            anterior
            and aula.data_original is None
            and Aula._ate_o_minuto(anterior) != Aula._ate_o_minuto(aula.data_hora_inicio)
        ):
            aula.data_original = anterior
        if commit:
            aula.save()
        return aula


class RegistrarAulaForm(forms.Form):
    """Task 31621 — Registrar aula realizada (CA-REG-01)."""

    conteudo_trabalhado = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "rows": 4,
                "class": "form-control",
                "minlength": 50,
                "aria-describedby": "conteudo-contador",
                # static/js/contador-caracteres.js
                "data-contador-minimo": 50,
                "data-contador-alvo": "conteudo-contador",
                "data-contador-botao": "btn-concluir",
            }
        ),
        label="Conteúdo ministrado (mínimo 50 caracteres)",
    )
    observacoes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )

    # US-30339 / Task 32582 — detalhes complementares (opcionais, CA-DET-01)
    material_utilizado = forms.CharField(
        required=False,
        label="Material utilizado",
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )
    avaliacao_desempenho = forms.ChoiceField(
        required=False,
        label="Avaliação do desempenho",
        choices=[("", "Não avaliado")] + list(Aula.Avaliacao.choices),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    recomendacoes = forms.CharField(
        required=False,
        label="Recomendações para as próximas aulas",
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )

    def clean_conteudo_trabalhado(self):
        conteudo = self.cleaned_data["conteudo_trabalhado"].strip()
        if len(conteudo) < 50:
            raise ValidationError("O conteúdo ministrado deve ter pelo menos 50 caracteres.")
        return conteudo


class DetalhesAulaForm(forms.ModelForm):
    """
    US-30339 / Task 32582 — informar ou corrigir os detalhes complementares
    de uma aula já realizada. A restrição a aulas REALIZADA (CA-DET-02) vive
    em Aula.clean(), executado pelo ModelForm na validação.
    """

    class Meta:
        model = Aula
        fields = ["material_utilizado", "avaliacao_desempenho", "recomendacoes"]
        labels = {
            "material_utilizado": "Material utilizado",
            "avaliacao_desempenho": "Avaliação do desempenho",
            "recomendacoes": "Recomendações para as próximas aulas",
        }
        widgets = {
            "material_utilizado": forms.Textarea(attrs={"rows": 3}),
            "recomendacoes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["avaliacao_desempenho"].choices = [("", "Não avaliado")] + list(
            Aula.Avaliacao.choices
        )
        for nome, field in self.fields.items():
            classe = "form-select" if nome == "avaliacao_desempenho" else "form-control"
            field.widget.attrs["class"] = classe


class RegistrarFaltaForm(forms.Form):
    """US-30340 — o tipo da falta é obrigatório: o professor escolhe, não há valor padrão."""

    TIPOS = [("JUSTIFICADA", "Justificada"), ("NAO_JUSTIFICADA", "Não justificada")]

    tipo_falta = forms.ChoiceField(
        label="Tipo da falta", choices=TIPOS, widget=forms.RadioSelect,
        error_messages={
            "required": "Informe se a falta foi justificada ou não justificada.",
            "invalid_choice": "Informe se a falta foi justificada ou não justificada.",
        },
    )
    observacoes = forms.CharField(
        label="Observações", required=False,
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )

    @property
    def justificada(self):
        return self.cleaned_data["tipo_falta"] == "JUSTIFICADA"


class _FormularioDeAula(forms.Form):
    """Base dos formulários de ação sobre uma aula (remarcar, cancelar): erros do modelo voltam para a tela."""

    def __init__(self, *args, aula, **kwargs):
        self.aula = aula
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-control")

    def _aplicar(self, funcao, *argumentos):
        try:
            return True, funcao(*argumentos)
        except ValidationError as erro:
            for campo, mensagens in erro.message_dict.items():
                alvo = campo if campo in self.fields else None
                for mensagem in mensagens:
                    self.add_error(None if campo == NON_FIELD_ERRORS else alvo, mensagem)
            return False, None


class RemarcarAulaForm(_FormularioDeAula):
    """US-30335 — Alterar data e horário da aula, com o motivo."""

    data_hora_inicio = forms.DateTimeField(
        label="Novo dia e horário", input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        error_messages={"required": "Informe o novo dia e horário.", "invalid": "Informe um dia e horário válidos."},
    )
    motivo_remarcacao = forms.CharField(
        label="Motivo da remarcação", max_length=255, strip=True,
        error_messages={"required": "Informe o motivo da remarcação."},
    )

    def __init__(self, *args, aula, **kwargs):
        super().__init__(*args, aula=aula, **kwargs)
        if not self.is_bound:
            self.initial["data_hora_inicio"] = timezone.localtime(aula.data_hora_inicio)

    def salvar(self):
        ok, _ = self._aplicar(
            self.aula.remarcar, self.cleaned_data["data_hora_inicio"], self.cleaned_data["motivo_remarcacao"]
        )
        return ok


class CancelarAulaForm(_FormularioDeAula):
    """US-30336 — Cancelar aula agendada, com o motivo."""

    motivo_cancelamento = forms.CharField(
        label="Motivo do cancelamento", max_length=255, strip=True,
        error_messages={"required": "Informe o motivo do cancelamento."},
    )

    def salvar(self):
        ok, _ = self._aplicar(self.aula.cancelar, self.cleaned_data["motivo_cancelamento"])
        return ok


class RecorrenciaForm(forms.Form):
    """US-30334 — Parâmetros da agenda recorrente semanal."""

    DIAS = [(0, "Segunda"), (1, "Terça"), (2, "Quarta"), (3, "Quinta"), (4, "Sexta"), (5, "Sábado"), (6, "Domingo")]

    aluno = forms.ModelChoiceField(
        queryset=Aluno.objects.none(), label="Aluno",
        error_messages={"required": "Escolha o aluno."},
    )
    dias_semana = forms.TypedMultipleChoiceField(
        label="Dias da semana", choices=DIAS, coerce=int, widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Escolha pelo menos um dia da semana."},
    )
    horario = forms.TimeField(
        label="Horário", input_formats=["%H:%M"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        error_messages={"required": "Informe o horário.", "invalid": "Informe um horário válido."},
    )
    duracao_minutos = forms.IntegerField(
        label="Duração (min)", min_value=1, max_value=480, initial=60,
        error_messages={"min_value": "A duração deve ser de pelo menos 1 minuto.",
                        "max_value": "A duração não pode passar de 480 minutos.",
                        "required": "Informe a duração."},
    )
    modalidade = forms.ChoiceField(label="Modalidade", choices=Aula.Modalidade.choices)
    local = forms.CharField(label="Local ou link", max_length=150, required=False)
    data_inicial = forms.DateField(
        label="De", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"required": "Informe a data inicial.", "invalid": "Informe uma data inicial válida."},
    )
    data_final = forms.DateField(
        label="Até", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"required": "Informe a data final.", "invalid": "Informe uma data final válida."},
    )

    def __init__(self, *args, professor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["aluno"].queryset = Aluno.objects.filter(professor=professor, situacao=Aluno.Situacao.ATIVO)
        for nome, campo in self.fields.items():
            if nome != "dias_semana":
                campo.widget.attrs.setdefault("class", "form-select" if isinstance(campo.widget, forms.Select) else "form-control")


class FiltroHistoricoForm(forms.Form):
    """US-30343 — Filtros do histórico de aulas do aluno: situação e período."""

    SITUACOES = [("", "Todas")] + [
        (Aula.Status.REALIZADA, "Realizada"), (Aula.Status.FALTA, "Falta"), (Aula.Status.CANCELADA, "Cancelada"),
    ]

    situacao = forms.ChoiceField(label="Situação", choices=SITUACOES, required=False)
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
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-select" if isinstance(campo.widget, forms.Select) else "form-control")

    def clean(self):
        dados = super().clean()
        if dados.get("de") and dados.get("ate") and dados["de"] > dados["ate"]:
            self.add_error("ate", "A data final não pode ser anterior à data inicial.")
        return dados
