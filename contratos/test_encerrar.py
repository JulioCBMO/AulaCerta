"""US-30331 — Cancelar (encerrar) contrato do aluno (CA-CON-08/09)."""
from datetime import date

import pytest
from django.urls import reverse

from agenda.models import Aula
from contratos import servicos
from contratos.conftest import aula_em, criar_aluno
from contratos.models import Contrato


def url(contrato):
    return reverse("contratos:encerrar", args=[contrato.pk])


def encerramento(data="2026-11-30", motivo="Mudou de cidade"):
    return {"data_fim": data, "motivo_encerramento": motivo}


class TestCaCon08Encerrar:
    def test_cenario_encerrar_em_30_11_lista_as_3_aulas_depois_da_data(self, logado, professor, aluno, contrato):
        antes = aula_em(professor, aluno, date(2026, 11, 20))
        depois = [aula_em(professor, aluno, date(2026, 12, d)) for d in (3, 10, 17)]

        resposta = logado.post(url(contrato), encerramento())

        contrato.refresh_from_db()
        assert resposta.status_code == 302
        assert (contrato.situacao, contrato.data_fim, contrato.motivo_encerramento) == (
            "ENCERRADO", date(2026, 11, 30), "Mudou de cidade")
        html = logado.get(resposta.url).content.decode()
        assert "Contrato encerrado" in html
        assert "3</strong> aulas agendadas após 30/11/2026" in html
        for aula in depois:
            assert reverse("agenda:detalhe", args=[aula.pk]) in html
        assert reverse("agenda:detalhe", args=[antes.pk]) not in html

    def test_nenhuma_aula_e_cancelada_automaticamente(self, logado, professor, aluno, contrato):
        aulas = [aula_em(professor, aluno, date(2026, 12, d)) for d in (3, 10)]

        logado.post(url(contrato), encerramento())

        assert all(Aula.objects.get(pk=a.pk).status == "AGENDADA" for a in aulas)

    def test_a_vigencia_em_aberto_e_fechada_na_data_do_encerramento(self, logado, contrato):
        logado.post(url(contrato), encerramento())

        vigencia = contrato.vigencias.get()
        assert vigencia.data_fim == date(2026, 11, 30)

    def test_so_lista_aulas_agendadas_do_proprio_aluno(self, logado, professor, aluno, contrato):
        outro = criar_aluno(professor, nome="Bruno Lima", cpf="11122233344")
        aula_em(professor, outro, date(2026, 12, 3))                                  # outro aluno
        aula_em(professor, aluno, date(2026, 12, 4), status=Aula.Status.CANCELADA)    # não agendada
        aula_em(professor, aluno, date(2026, 12, 5), status=Aula.Status.REALIZADA)    # não agendada
        propria = aula_em(professor, aluno, date(2026, 12, 6))

        servicos.encerrar_contrato(contrato, data_fim=date(2026, 11, 30), motivo="Fim")

        assert list(servicos.aulas_agendadas_apos_o_fim(contrato)) == [propria]

    @pytest.mark.parametrize("hora, minuto, deve_listar", [
        (23, 30, False),  # 30/11 às 23h30 (local) já é 01/12 em UTC: pertence ao dia 30, não entra
        (0, 30, True),    # 01/12 às 00h30 (local): primeiro dia depois do encerramento
    ])
    def test_a_fronteira_do_dia_usa_o_fuso_local(self, professor, aluno, contrato, hora, minuto, deve_listar):
        dia = date(2026, 11, 30) if hora == 23 else date(2026, 12, 1)
        aula = aula_em(professor, aluno, dia, hora, minuto)
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 11, 30), motivo="Fim")

        assert (aula in servicos.aulas_agendadas_apos_o_fim(contrato)) is deve_listar

    def test_sem_aulas_depois_diz_que_nao_ha(self, logado, contrato):
        logado.post(url(contrato), encerramento())

        assert "Nenhuma aula agendada depois do encerramento" in logado.get(
            reverse("contratos:detalhe", args=[contrato.pk])).content.decode()

    def test_a_ficha_passa_a_oferecer_novo_contrato(self, logado, aluno, contrato):
        logado.post(url(contrato), encerramento())

        ficha = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()

        assert "Sem contrato vigente" in ficha
        assert reverse("contratos:criar", args=[aluno.pk]) in ficha
        assert "Último contrato" in ficha and "30/11/2026" in ficha

    def test_a_tela_avisa_que_as_aulas_nao_serao_canceladas(self, logado, contrato):
        assert "não cancela" in logado.get(url(contrato)).content.decode()


class TestCaCon09MotivoObrigatorio:
    @pytest.mark.parametrize("motivo", ["", "   ", "\t\n"])
    def test_cenario_motivo_em_branco(self, logado, contrato, motivo):
        resposta = logado.post(url(contrato), encerramento(motivo=motivo))

        assert resposta.status_code == 200
        assert "O motivo do encerramento é obrigatório" in resposta.content.decode()
        contrato.refresh_from_db()
        assert contrato.situacao == "VIGENTE"  # nada mudou

    def test_o_servico_tambem_exige_o_motivo(self, contrato):
        from django.core.exceptions import ValidationError
        with pytest.raises(ValidationError):
            servicos.encerrar_contrato(contrato, data_fim=date(2026, 11, 30), motivo="  ")

    def test_o_motivo_e_guardado_sem_espacos_nas_pontas(self, logado, contrato):
        logado.post(url(contrato), encerramento(motivo="   Mudou de cidade   "))

        contrato.refresh_from_db()
        assert contrato.motivo_encerramento == "Mudou de cidade"

    def test_motivo_muito_longo_e_recusado(self, logado, contrato):
        resposta = logado.post(url(contrato), encerramento(motivo="x" * 256))

        assert resposta.status_code == 200
        contrato.refresh_from_db()
        assert contrato.situacao == "VIGENTE"


class TestOutrasValidacoes:
    def test_data_anterior_ao_inicio_da_vigencia(self, logado, contrato):
        resposta = logado.post(url(contrato), encerramento(data="2026-08-31"))

        assert "não pode ser anterior ao início da vigência atual (01/09/2026)" in resposta.content.decode()
        contrato.refresh_from_db()
        assert contrato.situacao == "VIGENTE"

    def test_encerrar_no_proprio_dia_de_inicio_e_permitido(self, logado, contrato):
        resposta = logado.post(url(contrato), encerramento(data="2026-09-01"))

        assert resposta.status_code == 302

    def test_encerrar_depois_de_uma_renovacao_usa_o_inicio_da_vigencia_atual(self, logado, contrato):
        servicos.renovar_contrato(contrato, valor=450, data_inicio=date(2026, 12, 1))

        resposta = logado.post(url(contrato), encerramento(data="2026-11-20"))

        assert "início da vigência atual (01/12/2026)" in resposta.content.decode()

    def test_contrato_ja_encerrado_nao_encerra_de_novo(self, logado, contrato):
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 10, 31), motivo="Fim")

        resposta = logado.post(url(contrato), encerramento(data="2026-11-30"), follow=True)

        assert "Este contrato já está encerrado" in resposta.content.decode()
        contrato.refresh_from_db()
        assert contrato.data_fim == date(2026, 10, 31)

    def test_data_invalida(self, logado, contrato):
        for data in ("", "2026-02-30", "amanhã"):
            assert logado.post(url(contrato), encerramento(data=data)).status_code == 200
        assert Contrato.objects.get().situacao == "VIGENTE"

    def test_exige_login(self, client, contrato):
        resposta = client.get(url(contrato))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))
