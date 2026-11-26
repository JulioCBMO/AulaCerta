"""
US-30334 — Criar agenda recorrente de aulas (CA-REC-01..03).

Gera, para cada dia da semana escolhido dentro do período, uma aula no mesmo
horário. Cada ocorrência passa pelas MESMAS validações do agendamento avulso
(Aula.clean: conflito de horário, aluno ativo, sem horário retroativo); a que
falhar não derruba as outras: fica registrada no resultado para o professor ver.

Regras de contrato (CA-REC-02): só gera para aluno com contrato VIGENTE, e o
período não pode começar antes do início do contrato.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import transaction
from django.utils import timezone

from contratos.models import Contrato

from .models import Aula

LIMITE_DIAS = 366


@dataclass
class ResultadoRecorrencia:
    criadas: list = field(default_factory=list)      # aulas gravadas
    conflitos: list = field(default_factory=list)    # início local de cada ocorrência que conflitou
    passadas: list = field(default_factory=list)     # ocorrências que já passaram (não são criadas)

    @property
    def resumo_criadas(self):
        n = len(self.criadas)
        return f"{n} aula{'s' if n != 1 else ''} criada{'s' if n != 1 else ''}."

    @property
    def resumo_conflitos(self):
        """'1 aula não foi criada por conflito: 12/11 às 14:00' (texto do BDD)."""
        if not self.conflitos:
            return ""
        n = len(self.conflitos)
        quando = ", ".join(f"{c:%d/%m} às {c:%H:%M}" for c in self.conflitos)
        sujeito = "1 aula não foi criada" if n == 1 else f"{n} aulas não foram criadas"
        return f"{sujeito} por conflito: {quando}"

    @property
    def resumo_passadas(self):
        if not self.passadas:
            return ""
        n = len(self.passadas)
        return f"{n} data{'s' if n != 1 else ''} já passou{'ram' if n != 1 else ''} e não foi{'ram' if n != 1 else ''} agendada{'s' if n != 1 else ''}."


def _erro(campo, mensagem):
    return ValidationError({campo: mensagem})


def ocorrencias(dias_semana, horario, data_inicial, data_final):
    """Datas/horas (no fuso local) de cada dia escolhido dentro do período, em ordem."""
    dias = set(dias_semana)
    resultado, dia = [], data_inicial
    while dia <= data_final:
        if dia.weekday() in dias:
            resultado.append(timezone.make_aware(datetime.combine(dia, horario)))
        dia += timedelta(days=1)
    return resultado


def gerar_agenda_recorrente(
    *, professor, aluno, dias_semana, horario, duracao_minutos, modalidade, local="",
    data_inicial, data_final,
):
    if aluno.professor_id != professor.pk:
        raise _erro("aluno", "Escolha o aluno.")
    if not dias_semana:
        raise _erro("dias_semana", "Escolha pelo menos um dia da semana.")
    if data_final < data_inicial:
        raise _erro("data_final", "A data final não pode ser anterior à data inicial.")
    if (data_final - data_inicial).days + 1 > LIMITE_DIAS:
        raise _erro("data_final", f"O período não pode passar de {LIMITE_DIAS} dias.")

    contrato = Contrato.objects.filter(aluno=aluno, situacao=Contrato.Situacao.VIGENTE).first()
    if contrato is None:
        raise _erro(NON_FIELD_ERRORS, "É preciso um contrato vigente para gerar a agenda recorrente.")
    if data_inicial < contrato.data_inicio:
        raise _erro(
            "data_inicial",
            f"O período precisa começar a partir do início do contrato ({contrato.data_inicio:%d/%m/%Y}).",
        )
    if not aluno.is_ativo():
        raise _erro(NON_FIELD_ERRORS, "Só é possível agendar aulas para alunos com situação ATIVO.")

    datas = ocorrencias(dias_semana, horario, data_inicial, data_final)
    if not datas:
        raise _erro("dias_semana", "Nenhuma data do período cai nos dias escolhidos.")

    resultado = ResultadoRecorrencia()
    with transaction.atomic():
        for inicio in datas:
            aula = Aula(
                professor=professor, aluno=aluno, data_hora_inicio=inicio,
                duracao_minutos=duracao_minutos, modalidade=modalidade, local=local,
            )
            try:
                with transaction.atomic():  # ponto de salvamento: a falha de uma não afeta as demais
                    aula.full_clean()
                    aula.save()
            except ValidationError as erro:
                mensagens = " ".join(m for lista in erro.message_dict.values() for m in lista)
                if "retroativa" in mensagens:
                    resultado.passadas.append(inicio)
                elif "Conflito de horário" in mensagens:
                    resultado.conflitos.append(inicio)
                else:
                    raise  # outro motivo (ex.: dado inválido): desfaz tudo e mostra o erro
            else:
                resultado.criadas.append(aula)
    return resultado
