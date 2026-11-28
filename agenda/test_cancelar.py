"""US-30336 — Cancelar aula agendada (prazo, cobrança e motivo)."""
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Professor
from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno, local, nova_aula  # noqa: F401
from agenda.models import Aula

MOTIVO = "Viagem"


def url(aula):
    return reverse("agenda:cancelar", args=[aula.pk])


def em(horas, professor, aluno):
    return nova_aula(professor, aluno, timezone.now() + timedelta(hours=horas))


class TestAvisoEPrazo:
    def test_cenario_dentro_do_prazo_nao_cobra(self, logado, professor, aluno):
        aula = em(48, professor, aluno)

        resposta = logado.post(url(aula), {"motivo_cancelamento": MOTIVO})

        aula.refresh_from_db()
        assert (aula.status, aula.cobravel, aula.motivo_cancelamento) == ("CANCELADA", False, MOTIVO)
        assert "Dentro do prazo: a aula não será cobrada" in logado.get(resposta.url).content.decode()

    def test_cenario_fora_do_prazo_cobra(self, logado, professor, aluno):
        aula = em(5, professor, aluno)

        resposta = logado.post(url(aula), {"motivo_cancelamento": MOTIVO})

        aula.refresh_from_db()
        assert (aula.status, aula.cobravel) == ("CANCELADA", True)
        assert "Cancelamento fora do prazo: a aula será cobrada" in logado.get(resposta.url).content.decode()

    def test_o_aviso_aparece_antes_de_confirmar(self, logado, professor, aluno):
        aula = em(5, professor, aluno)

        html = logado.get(url(aula)).content.decode()

        assert "Cancelamento fora do prazo:" in html and "a aula será cobrada" in html
        assert "24 horas" in html  # mostra a regra que está valendo
        aula.refresh_from_db()
        assert aula.status == "AGENDADA"  # só olhar não cancela

    def test_dentro_do_prazo_o_aviso_e_tranquilizador(self, logado, professor, aluno):
        html = logado.get(url(em(48, professor, aluno))).content.decode()

        assert "Dentro do prazo:" in html and "não será cobrada" in html

    def test_a_fronteira_e_exatamente_a_antecedencia(self, professor, aluno):
        inicio = timezone.now() + timedelta(days=3)
        no_limite = nova_aula(professor, aluno, inicio)
        um_segundo_depois = nova_aula(professor, aluno, inicio + timedelta(hours=2))

        assert no_limite.cancelar(MOTIVO, agora=inicio - timedelta(hours=24)) is False
        assert um_segundo_depois.cancelar(
            MOTIVO, agora=um_segundo_depois.data_hora_inicio - timedelta(hours=24) + timedelta(seconds=1)) is True

    @pytest.mark.parametrize("antecedencia, horas, cobra", [(12, 13, False), (12, 11, True), (0, 1, False), (72, 71, True)])
    def test_respeita_a_antecedencia_das_preferencias(self, professor, aluno, antecedencia, horas, cobra):
        Professor.objects.filter(user=professor).update(antecedencia_minima_cancelamento_horas=antecedencia)
        aula = em(horas, professor, aluno)

        assert aula.cancelar(MOTIVO) is cobra

    def test_aula_que_ja_passou_e_fora_do_prazo(self, professor, aluno):
        aula = nova_aula(professor, aluno, timezone.now() - timedelta(hours=2))

        assert aula.cancelar(MOTIVO) is True

    def test_conta_antiga_sem_preferencias_usa_o_padrao_de_24_horas(self, logado, professor, aluno):
        Professor.objects.filter(user=professor).delete()
        aula = em(5, professor, aluno)

        resposta = logado.post(url(aula), {"motivo_cancelamento": MOTIVO})

        assert resposta.status_code == 302
        aula.refresh_from_db()
        assert aula.cobravel is True


class TestMotivoEStatus:
    @pytest.mark.parametrize("motivo", ["", "   ", "\n"])
    def test_motivo_obrigatorio(self, logado, professor, aluno, motivo):
        aula = em(48, professor, aluno)

        resposta = logado.post(url(aula), {"motivo_cancelamento": motivo})

        assert resposta.status_code == 200
        assert "Informe o motivo do cancelamento" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.status == "AGENDADA"

    def test_o_modelo_tambem_exige_o_motivo(self, professor, aluno):
        with pytest.raises(ValidationError):
            em(48, professor, aluno).cancelar("  ")

    def test_motivo_muito_longo(self, logado, professor, aluno):
        aula = em(48, professor, aluno)

        assert logado.post(url(aula), {"motivo_cancelamento": "x" * 256}).status_code == 200

    @pytest.mark.parametrize("status", ["REALIZADA", "CANCELADA", "FALTA"])
    def test_so_aula_agendada_pode_ser_cancelada(self, logado, professor, aluno, status):
        aula = em(48, professor, aluno)
        Aula.objects.filter(pk=aula.pk).update(status=status, conteudo_trabalhado="x" * 60)

        resposta = logado.post(url(aula), {"motivo_cancelamento": MOTIVO}, follow=True)

        assert "Somente aulas agendadas podem ser canceladas" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.status == status and aula.motivo_cancelamento == ""

    def test_registra_quando_foi_cancelada(self, professor, aluno):
        aula = em(48, professor, aluno)

        aula.cancelar(MOTIVO)

        aula.refresh_from_db()
        assert aula.data_registro is not None


class TestEfeitosDoCancelamento:
    def test_o_horario_volta_a_ficar_livre(self, professor, aluno):
        aula = em(48, professor, aluno)
        horario = aula.data_hora_inicio
        aula.cancelar(MOTIVO)

        outra = Aula(professor=professor, aluno=aluno, data_hora_inicio=horario, duracao_minutos=60)

        outra.full_clean()

    def test_aula_cancelada_nao_e_editavel_nem_remarcavel(self, logado, professor, aluno):
        aula = em(48, professor, aluno)
        aula.cancelar(MOTIVO)

        assert logado.get(reverse("agenda:editar", args=[aula.pk])).status_code == 302
        assert logado.get(reverse("agenda:remarcar", args=[aula.pk])).status_code == 302

    def test_o_detalhe_mostra_motivo_e_se_foi_cobrada(self, logado, professor, aluno):
        cobrada = em(5, professor, aluno)
        gratis = em(80, professor, aluno)
        cobrada.cancelar("Atraso"); gratis.cancelar("Viagem")

        html_cobrada = logado.get(reverse("agenda:detalhe", args=[cobrada.pk])).content.decode()
        html_gratis = logado.get(reverse("agenda:detalhe", args=[gratis.pk])).content.decode()

        assert "Atraso" in html_cobrada and "Cancelamento cobrado:</strong> Sim" in html_cobrada
        assert "Viagem" in html_gratis and "Cancelamento cobrado:</strong> Não" in html_gratis
        assert "Cancelada (cobrável)" in html_cobrada and "Cancelada (cobrável)" not in html_gratis

    def test_a_agenda_destaca_a_aula_cobravel(self, logado, professor, aluno):
        aula = em(5, professor, aluno)
        aula.cancelar(MOTIVO)
        dia = timezone.localtime(aula.data_hora_inicio).date().isoformat()

        html = logado.get(reverse("agenda:listar"), {"visao": "dia", "data": dia}).content.decode()

        assert "Cancelada (cobrável)" in html and "aula--cancelada" in html

    def test_o_botao_cancelar_so_aparece_para_aula_agendada(self, logado, professor, aluno):
        aula = em(48, professor, aluno)
        assert url(aula) in logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()
        aula.cancelar(MOTIVO)
        assert url(aula) not in logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()


class TestBancoEIsolamento:
    def test_o_banco_so_aceita_cobravel_em_aula_cancelada(self, professor, aluno):
        aula = em(48, professor, aluno)

        with pytest.raises(IntegrityError), transaction.atomic():
            Aula.objects.filter(pk=aula.pk).update(cobravel=True)

    def test_aula_de_outro_professor_da_404(self, client, outro_professor, professor, aluno):
        aula = em(48, professor, aluno)
        client.force_login(outro_professor)

        assert client.get(url(aula)).status_code == 404
        assert client.post(url(aula), {"motivo_cancelamento": MOTIVO}).status_code == 404
        aula.refresh_from_db()
        assert aula.status == "AGENDADA"

    def test_exige_login(self, client, professor, aluno):
        resposta = client.get(url(em(48, professor, aluno)))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))
