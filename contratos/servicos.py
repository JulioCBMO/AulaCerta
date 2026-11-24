"""
Regras de negócio dos contratos.

Ficam aqui (e não nos formulários) para valerem para qualquer chamador. Cada
operação roda em uma transação e trava a linha que está alterando, de modo que
dois cliques simultâneos não criem dois contratos vigentes nem duas vigências
abertas; e, no limite, o banco tem índices únicos parciais para barrar isso.
"""
from datetime import datetime, time, timedelta

from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import transaction
from django.utils import timezone

from alunos.models import Aluno

from .models import MSG_JA_VIGENTE, MSG_VALOR, Contrato, ContratoVigencia

MSG_MOTIVO = "O motivo do encerramento é obrigatório."
MSG_DATA_VIGENCIA = "A data deve ser posterior ao início da vigência atual."


def _validar_valor(valor):
    if valor is None or valor <= 0:
        raise ValidationError({"valor": MSG_VALOR})


def criar_contrato(*, aluno, modalidade, valor, carga_horaria_semanal, data_inicio):
    """US-30327. Cria o contrato e a sua primeira vigência."""
    _validar_valor(valor)
    with transaction.atomic():
        aluno = Aluno.objects.select_for_update().get(pk=aluno.pk)  # serializa por aluno
        if not aluno.is_ativo():
            raise ValidationError({NON_FIELD_ERRORS: "Só é possível criar contrato para aluno ativo."})
        if Contrato.objects.filter(aluno=aluno, situacao=Contrato.Situacao.VIGENTE).exists():
            raise ValidationError({NON_FIELD_ERRORS: MSG_JA_VIGENTE})

        contrato = Contrato(
            aluno=aluno, modalidade=modalidade, carga_horaria_semanal=carga_horaria_semanal,
            data_inicio=data_inicio,
        )
        contrato.full_clean()
        contrato.save()
        ContratoVigencia.objects.create(contrato=contrato, valor=valor, data_inicio=data_inicio)
    return contrato


def renovar_contrato(contrato, *, valor, data_inicio):
    """
    US-30330. A vigência em aberto termina no dia anterior ao novo início e a nova
    começa em `data_inicio`, na mesma transação (CA-CON-06). O novo início precisa
    ser posterior ao início da vigência atual (CA-CON-07).
    """
    _validar_valor(valor)
    with transaction.atomic():
        contrato = Contrato.objects.select_for_update().get(pk=contrato.pk)
        if not contrato.vigente:
            raise ValidationError({NON_FIELD_ERRORS: "Só é possível renovar um contrato vigente."})
        atual = contrato.vigencias.select_for_update().get(data_fim__isnull=True)
        if data_inicio <= atual.data_inicio:
            raise ValidationError({"data_inicio": MSG_DATA_VIGENCIA})

        atual.data_fim = data_inicio - timedelta(days=1)
        atual.save(update_fields=["data_fim"])
        return ContratoVigencia.objects.create(contrato=contrato, valor=valor, data_inicio=data_inicio)


def encerrar_contrato(contrato, *, data_fim, motivo):
    """
    US-30331. Exige o motivo (CA-CON-09) e não cancela nenhuma aula (CA-CON-08).

    O objeto recebido também sai atualizado: quem chamou pode usá-lo em seguida
    sem precisar recarregar do banco.
    """
    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError({"motivo_encerramento": MSG_MOTIVO})
    with transaction.atomic():
        travado = Contrato.objects.select_for_update().get(pk=contrato.pk)
        if not travado.vigente:
            raise ValidationError({NON_FIELD_ERRORS: "Este contrato já está encerrado."})
        atual = travado.vigencias.select_for_update().get(data_fim__isnull=True)
        if data_fim < atual.data_inicio:
            raise ValidationError({
                "data_fim": "A data de encerramento não pode ser anterior ao início da vigência "
                            f"atual ({atual.data_inicio:%d/%m/%Y}).",
            })

        atual.data_fim = data_fim
        atual.save(update_fields=["data_fim"])
        travado.data_fim = data_fim
        travado.motivo_encerramento = motivo[:255]
        travado.situacao = Contrato.Situacao.ENCERRADO
        travado.save(update_fields=["data_fim", "motivo_encerramento", "situacao"])

    contrato.data_fim = travado.data_fim
    contrato.motivo_encerramento = travado.motivo_encerramento
    contrato.situacao = travado.situacao
    return contrato


def aulas_agendadas_apos_o_fim(contrato):
    """Aulas ainda AGENDADAS do aluno em dias depois do encerramento (CA-CON-08)."""
    from agenda.models import Aula  # import tardio: agenda também usa contratos

    if contrato.data_fim is None:
        return Aula.objects.none()
    primeiro_instante = timezone.make_aware(datetime.combine(contrato.data_fim + timedelta(days=1), time.min))
    return (
        Aula.objects.filter(
            aluno=contrato.aluno, status=Aula.Status.AGENDADA, data_hora_inicio__gte=primeiro_instante,
        )
        .select_related("aluno")
        .order_by("data_hora_inicio")
    )
