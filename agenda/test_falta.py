"""US-30340 / US-30341 — Registrar falta do aluno e consultar as faltas."""
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from agenda.apoio_s3 import aluno, aluno_do_outro, local, nova_aula  # noqa: F401
from agenda.models import Aula

TIPO_ERRO = "Informe se a falta foi justificada ou não justificada"


def url(aula):
    return reverse("agenda:registrar_falta", args=[aula.pk])


@pytest.fixture
def aula(professor, aluno):
    return nova_aula(professor, aluno, timezone.now() + timedelta(days=2))


class TestRegistrarFalta:
    def test_a_tela_oferece_os_dois_tipos_e_nenhum_vem_marcado(self, logado, aula):
        html = logado.get(url(aula)).content.decode()

        assert "Justificada" in html and "Não justificada" in html
        assert "checked" not in html  # o professor precisa escolher: sem valor padrão

    def test_cenario_falta_justificada_com_observacao(self, logado, aula):
        resposta = logado.post(url(aula), {"tipo_falta": "JUSTIFICADA", "observacoes": "Avisou pelo WhatsApp"})

        aula.refresh_from_db()
        assert resposta.status_code == 302 and resposta.url == reverse("agenda:detalhe", args=[aula.pk])
        assert (aula.status, aula.tipo_falta, aula.observacoes) == ("FALTA", "JUSTIFICADA", "Avisou pelo WhatsApp")
        assert aula.data_registro is not None
        html = logado.get(resposta.url).content.decode()
        assert "Falta (justificada)" in html and "Avisou pelo WhatsApp" in html
        assert "Observações da falta" in html and "Observações pedagógicas" not in html

    def test_falta_nao_justificada(self, logado, aula):
        logado.post(url(aula), {"tipo_falta": "NAO_JUSTIFICADA"})

        aula.refresh_from_db()
        assert aula.tipo_falta == "NAO_JUSTIFICADA"
        assert "Falta (não justificada)" in logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()

    def test_a_falta_aparece_na_agenda_com_o_icone_de_falta(self, logado, aula):
        logado.post(url(aula), {"tipo_falta": "JUSTIFICADA"})
        dia = timezone.localtime(aula.data_hora_inicio).date().isoformat()

        html = logado.get(reverse("agenda:listar"), {"visao": "dia", "data": dia}).content.decode()

        assert "aula--falta" in html and "Falta (justificada)" in html

    def test_a_falta_liberta_o_botao_de_nova_acao(self, logado, aula):
        logado.post(url(aula), {"tipo_falta": "JUSTIFICADA"})

        html = logado.get(reverse("agenda:detalhe", args=[aula.pk])).content.decode()

        assert url(aula) not in html  # aula com falta não oferece registrar falta de novo


class TestTipoObrigatorio:
    @pytest.mark.parametrize("dados", [{}, {"observacoes": "sem tipo"}, {"tipo_falta": ""}, {"tipo_falta": "TALVEZ"}])
    def test_sem_um_tipo_valido_a_falta_nao_e_registrada(self, logado, aula, dados):
        resposta = logado.post(url(aula), dados)

        assert resposta.status_code == 200
        assert TIPO_ERRO in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.status == "AGENDADA" and aula.tipo_falta == ""

    def test_o_modelo_tambem_exige_o_tipo(self, aula):
        with pytest.raises(ValidationError) as erro:
            aula.registrar_falta(justificada=None)

        assert TIPO_ERRO in str(erro.value)
        aula.refresh_from_db()
        assert aula.status == "AGENDADA"

    @pytest.mark.parametrize("justificada, tipo", [(True, "JUSTIFICADA"), (False, "NAO_JUSTIFICADA")])
    def test_o_modelo_aceita_verdadeiro_e_falso(self, aula, justificada, tipo):
        aula.registrar_falta(justificada=justificada)

        assert aula.tipo_falta == tipo


class TestSoAulaAgendada:
    @pytest.mark.parametrize("status", ["REALIZADA", "FALTA", "CANCELADA"])
    def test_cenario_aula_que_nao_esta_agendada_nao_recebe_falta(self, logado, aula, status):
        Aula.objects.filter(pk=aula.pk).update(status=status, conteudo_trabalhado="x" * 60)

        resposta = logado.post(url(aula), {"tipo_falta": "JUSTIFICADA"}, follow=True)

        assert "Somente aulas agendadas podem ter falta registrada" in resposta.content.decode()
        aula.refresh_from_db()
        assert aula.status == status and aula.tipo_falta == ""

    def test_o_modelo_tambem_recusa(self, aula):
        Aula.objects.filter(pk=aula.pk).update(status="REALIZADA", conteudo_trabalhado="x" * 60)
        aula.refresh_from_db()

        with pytest.raises(ValidationError) as erro:
            aula.registrar_falta(justificada=True)

        assert "Somente aulas agendadas podem ter falta registrada" in str(erro.value)

    def test_aula_de_outro_professor_da_404(self, client, outro_professor, aula):
        client.force_login(outro_professor)

        assert client.get(url(aula)).status_code == 404
        assert client.post(url(aula), {"tipo_falta": "JUSTIFICADA"}).status_code == 404

    def test_exige_login(self, client, aula):
        resposta = client.get(url(aula))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))


class TestConsultarFaltas:
    """US-30341: as faltas se consultam pelo histórico do aluno (filtro Falta)."""

    def test_o_filtro_de_falta_do_historico_lista_so_as_faltas(self, logado, professor, aluno):
        falta = nova_aula(professor, aluno, local(timezone.localdate() - timedelta(days=3), 10),
                          status="FALTA", tipo_falta="JUSTIFICADA", observacoes="Doente")
        nova_aula(professor, aluno, local(timezone.localdate() - timedelta(days=2), 10),
                  status="REALIZADA", conteudo_trabalhado="x" * 60)

        html = logado.get(reverse("agenda:historico", args=[aluno.pk]), {"situacao": "FALTA"}).content.decode()

        assert reverse("agenda:detalhe", args=[falta.pk]) in html
        assert "Falta (justificada)" in html and "Doente" in html
        assert html.count("<tr>") == 2  # cabeçalho + a falta

    def test_a_falta_aparece_no_filtro_de_status_da_agenda(self, logado, professor, aluno):
        falta = nova_aula(professor, aluno, local(timezone.localdate() + timedelta(days=1), 10),
                          status="FALTA", tipo_falta="NAO_JUSTIFICADA")
        dia = timezone.localtime(falta.data_hora_inicio).date().isoformat()

        html = logado.get(reverse("agenda:listar"), {"visao": "dia", "data": dia, "status": "FALTA"}).content.decode()

        assert reverse("agenda:detalhe", args=[falta.pk]) in html
