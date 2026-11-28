"""US-30335 — Alterar data e horário da aula (remarcação)."""
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno, local, nova_aula  # noqa: F401
from agenda.models import Aula

MOTIVO = "Aluna em prova"


def url(aula):
    return reverse("agenda:remarcar", args=[aula.pk])


def dia(dias=5):
    return timezone.localdate() + timedelta(days=dias)


def post(inicio, motivo=MOTIVO):
    return {"data_hora_inicio": timezone.localtime(inicio).strftime("%Y-%m-%dT%H:%M"), "motivo_remarcacao": motivo}


@pytest.fixture
def aula(professor, aluno):
    return nova_aula(professor, aluno, local(dia(5), 14))


class TestRemarcar:
    def test_a_tela_vem_com_o_horario_atual_no_fuso_local(self, logado, aula):
        resposta = logado.get(url(aula))

        esperado = timezone.localtime(aula.data_hora_inicio).strftime("%Y-%m-%dT%H:%M")
        assert resposta.status_code == 200
        assert f'value="{esperado}"' in resposta.content.decode()
        assert "Aluno" in resposta.content.decode()

    def test_cenario_remarcar_com_motivo(self, logado, aula):
        antigo = aula.data_hora_inicio
        novo = local(dia(6), 16)

        resposta = logado.post(url(aula), post(novo))

        assert resposta.status_code == 302 and resposta.url == reverse("agenda:detalhe", args=[aula.pk])
        aula.refresh_from_db()
        assert aula.data_hora_inicio == novo
        assert aula.data_original == antigo
        assert aula.motivo_remarcacao == MOTIVO
        assert aula.status == "AGENDADA"
        assert "Aula remarcada" in logado.get(resposta.url).content.decode()

    def test_o_detalhe_mostra_de_quando_foi_remarcada_e_o_motivo(self, logado, aula):
        antigo = timezone.localtime(aula.data_hora_inicio)
        logado.post(url(aula), post(local(dia(6), 16)))

        html = logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()

        assert f"de {antigo:%d/%m/%Y %H:%M} — {MOTIVO}" in html

    def test_aula_nunca_remarcada_nao_mostra_remarcacao(self, logado, aula):
        assert "Remarcada" not in logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()

    def test_a_segunda_remarcacao_mantem_a_primeira_data_e_troca_o_motivo(self, logado, aula):
        primeira = aula.data_hora_inicio
        logado.post(url(aula), post(local(dia(6), 16), "Viagem"))
        logado.post(url(aula), post(local(dia(7), 9), "Consulta médica"))

        aula.refresh_from_db()
        assert aula.data_original == primeira
        assert aula.motivo_remarcacao == "Consulta médica"
        assert aula.data_hora_inicio == local(dia(7), 9)

    def test_o_horario_antigo_fica_livre(self, logado, professor, aluno, aula):
        antigo = aula.data_hora_inicio
        logado.post(url(aula), post(local(dia(6), 16)))

        outra = Aula(professor=professor, aluno=aluno, data_hora_inicio=antigo, duracao_minutos=60)

        outra.full_clean()  # sem conflito: não levanta

    def test_remarcar_para_logo_depois_de_outra_aula_e_permitido(self, logado, professor, aluno, aula):
        nova_aula(professor, criar_aluno(professor, nome="Bruno", cpf="11122233344"), local(dia(6), 15))  # 15h-16h

        resposta = logado.post(url(aula), post(local(dia(6), 16)))  # começa quando a outra termina

        assert resposta.status_code == 302


class TestConflitoESeguranca:
    def test_cenario_conflito_de_horario_nao_altera_a_aula(self, logado, professor, aula):
        nova_aula(professor, criar_aluno(professor, nome="Bruno", cpf="11122233344"), local(dia(6), 15))
        antigo = aula.data_hora_inicio

        resposta = logado.post(url(aula), post(local(dia(6), 15, 30)))

        assert resposta.status_code == 200
        assert "Conflito de horário detectado" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.data_hora_inicio == antigo
        assert aula.data_original is None and aula.motivo_remarcacao == ""

    def test_aula_de_outro_professor_nao_conflita(self, logado, outro_professor, aluno_do_outro, aula):
        nova_aula(outro_professor, aluno_do_outro, local(dia(6), 15))

        assert logado.post(url(aula), post(local(dia(6), 15))).status_code == 302

    def test_horario_no_passado_e_recusado(self, logado, aula):
        resposta = logado.post(url(aula), post(timezone.now() - timedelta(days=1)))

        assert "retroativa" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.data_original is None

    def test_mesmo_horario_e_recusado(self, logado, aula):
        resposta = logado.post(url(aula), post(aula.data_hora_inicio))

        assert "devem ser diferentes dos atuais" in resposta.content.decode()

    @pytest.mark.parametrize("motivo", ["", "   ", "\t"])
    def test_motivo_obrigatorio(self, logado, aula, motivo):
        resposta = logado.post(url(aula), post(local(dia(6), 16), motivo))

        assert resposta.status_code == 200
        assert "Informe o motivo da remarcação" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.data_original is None

    def test_motivo_muito_longo(self, logado, aula):
        assert logado.post(url(aula), post(local(dia(6), 16), "x" * 256)).status_code == 200

    @pytest.mark.parametrize("valor", ["", "ontem", "2026-13-45T10:00"])
    def test_data_invalida(self, logado, aula, valor):
        resposta = logado.post(url(aula), {"data_hora_inicio": valor, "motivo_remarcacao": MOTIVO})

        assert resposta.status_code == 200
        aula.refresh_from_db()
        assert aula.data_original is None

    @pytest.mark.parametrize("status", ["REALIZADA", "CANCELADA", "FALTA"])
    def test_aula_que_nao_esta_agendada_nao_remarca(self, logado, aula, status):
        Aula.objects.filter(pk=aula.pk).update(status=status, conteudo_trabalhado="x" * 60)

        resposta = logado.post(url(aula), post(local(dia(6), 16)), follow=True)

        assert "Somente aulas com status Agendada podem ser remarcadas" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.data_original is None

    def test_o_modelo_restaura_o_horario_quando_a_validacao_falha(self, professor, aula):
        antigo = aula.data_hora_inicio

        with pytest.raises(ValidationError):
            aula.remarcar(timezone.now() - timedelta(days=1), MOTIVO)

        assert aula.data_hora_inicio == antigo  # o objeto em memória também continua igual
        assert aula.data_original is None

    def test_aula_de_outro_professor_da_404(self, client, outro_professor, aula):
        client.force_login(outro_professor)

        assert client.get(url(aula)).status_code == 404
        assert client.post(url(aula), post(local(dia(6), 16))).status_code == 404

    def test_exige_login(self, client, aula):
        resposta = client.get(url(aula))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))

    def test_o_botao_remarcar_so_aparece_para_aula_agendada(self, logado, aula):
        assert url(aula) in logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()
        Aula.objects.filter(pk=aula.pk).update(status="CANCELADA")
        assert url(aula) not in logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()


class TestEdicaoTambemRegistraAOriginal:
    """A edição da US-30333 e a remarcação não podem deixar histórico diferente."""

    def dados(self, aula, inicio):
        return {"data_hora_inicio": timezone.localtime(inicio).strftime("%Y-%m-%dT%H:%M"),
                "duracao_minutos": aula.duracao_minutos, "modalidade": aula.modalidade, "local": aula.local}

    def test_mudar_o_horario_pela_edicao_guarda_a_data_original(self, logado, aula):
        antigo = aula.data_hora_inicio

        logado.post(reverse("agenda:editar", args=[aula.pk]), self.dados(aula, local(dia(6), 9)))

        aula.refresh_from_db()
        assert aula.data_original == antigo
        assert aula.motivo_remarcacao == ""  # a edição não pede motivo

    def test_mudar_so_a_modalidade_nao_marca_como_remarcada(self, logado, aula):
        dados = self.dados(aula, aula.data_hora_inicio)
        dados["modalidade"] = "ONLINE"

        logado.post(reverse("agenda:editar", args=[aula.pk]), dados)

        aula.refresh_from_db()
        assert aula.modalidade == "ONLINE" and aula.data_original is None

    def test_o_detalhe_mostra_a_remarcacao_sem_motivo(self, logado, aula):
        antigo = timezone.localtime(aula.data_hora_inicio)
        logado.post(reverse("agenda:editar", args=[aula.pk]), self.dados(aula, local(dia(6), 9)))

        html = logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()

        assert f"de {antigo:%d/%m/%Y %H:%M}" in html and " — " not in html.split("Remarcada")[1].split("</p>")[0]
