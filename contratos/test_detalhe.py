"""US-30329 — Visualizar informações do contrato (CA-CON-04/05)."""
from datetime import date

from django.urls import reverse

from contratos import servicos
from contratos.conftest import novo_contrato


def url(contrato):
    return reverse("contratos:detalhe", args=[contrato.pk])


class TestCaCon04InformacoesDoContrato:
    def test_cenario_mostra_modalidade_valor_carga_inicio_e_situacao(self, logado, contrato):
        html = logado.get(url(contrato)).content.decode()

        assert "Mensalidade fixa" in html
        assert "R$ 400,00" in html
        assert "2 horas por semana" in html
        assert "01/09/2026" in html
        assert "Vigente" in html

    def test_carga_horaria_de_uma_hora_fica_no_singular(self, logado, aluno):
        contrato = novo_contrato(aluno, carga="1")

        assert "1 hora por semana" in logado.get(url(contrato)).content.decode()

    def test_mostra_o_historico_de_vigencias_com_a_atual_em_vigor(self, logado, contrato):
        servicos.renovar_contrato(contrato, valor=450, data_inicio=date(2026, 12, 1))

        html = logado.get(url(contrato)).content.decode()

        assert "01/09/2026 a 30/11/2026" in html and "R$ 400,00" in html
        assert "01/12/2026 a" in html and "em vigor" in html and "R$ 450,00" in html

    def test_a_ficha_leva_ao_contrato(self, logado, aluno, contrato):
        ficha = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()

        assert url(contrato) in ficha
        assert "Ver contrato" in ficha

    def test_contrato_vigente_oferece_renovar_e_encerrar(self, logado, contrato):
        html = logado.get(url(contrato)).content.decode()

        assert reverse("contratos:renovar", args=[contrato.pk]) in html
        assert reverse("contratos:encerrar", args=[contrato.pk]) in html

    def test_contrato_encerrado_mostra_data_e_motivo_e_nao_oferece_acoes(self, logado, contrato):
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 11, 30), motivo="Mudou de cidade")

        html = logado.get(url(contrato)).content.decode()

        assert "Encerrado" in html and "30/11/2026" in html and "Mudou de cidade" in html
        assert reverse("contratos:renovar", args=[contrato.pk]) not in html
        assert reverse("contratos:encerrar", args=[contrato.pk]) not in html


class TestCaCon05Isolamento:
    def test_cenario_contrato_de_outro_professor_da_pagina_nao_encontrada(self, logado, aluno_do_outro):
        alheio = novo_contrato(aluno_do_outro)

        resposta = logado.get(url(alheio))

        assert resposta.status_code == 404
        assert "Página não encontrada" in resposta.content.decode()

    def test_as_acoes_tambem_sao_bloqueadas(self, logado, aluno_do_outro):
        alheio = novo_contrato(aluno_do_outro)

        for rota in ("contratos:renovar", "contratos:encerrar"):
            assert logado.get(reverse(rota, args=[alheio.pk])).status_code == 404
            assert logado.post(reverse(rota, args=[alheio.pk]), {}).status_code == 404

    def test_contrato_inexistente(self, logado):
        assert logado.get(reverse("contratos:detalhe", args=[999999])).status_code == 404

    def test_exige_login(self, client, contrato):
        resposta = client.get(url(contrato))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))
