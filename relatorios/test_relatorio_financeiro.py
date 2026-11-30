"""US-30354 — Relatório financeiro (CA-RFIN-01, CA-RFIN-02, CA-RFIN-03)."""
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno  # noqa: F401
from financeiro.apoio_s3 import dias, mensalidade, mes, pagar
from relatorios import servicos
from relatorios.apoio import linhas_csv

# Competências de 2025: os vencimentos ficam sempre no passado, e o "em atraso" é estável.
PERIODO = {"de": "2025-09", "ate": "2025-11"}
D = Decimal


def url():
    return reverse("relatorios:financeiro")


@pytest.fixture
def trimestre(professor, aluno):
    """
    Setembro: R$ 300 todo pago. Outubro: R$ 300, pago R$ 100. Novembro: R$ 300, nada pago.
    Bruno só tem outubro: R$ 200, nada pago.
    """
    bruno = criar_aluno(professor, nome="Bruno", cpf="22222222222")
    set_ = mensalidade(aluno, "300.00", date(2025, 9, 1), date(2025, 9, 10))
    out = mensalidade(aluno, "300.00", date(2025, 10, 1), date(2025, 10, 10))
    mensalidade(aluno, "300.00", date(2025, 11, 1), date(2025, 11, 10))
    mensalidade(bruno, "200.00", date(2025, 10, 1), date(2025, 10, 10))
    pagar(set_, "300.00", dia=date(2025, 9, 11))
    pagar(out, "100.00", dia=date(2025, 10, 12))
    return aluno, bruno


def tabela(resposta):
    return [
        (l["competencia"], l["faturado"], l["recebido"], l["em_aberto"], l["em_atraso"])
        for l in resposta.context["linhas"]
    ]


class TestCaRfin01Trimestre:
    def test_cenario_faturado_recebido_em_aberto_e_em_atraso_por_mes(self, logado, trimestre):
        resposta = logado.get(url(), PERIODO)

        assert tabela(resposta) == [
            (date(2025, 9, 1), D("300"), D("300"), D("0"), D("0")),
            (date(2025, 10, 1), D("500"), D("100"), D("400"), D("400")),
            (date(2025, 11, 1), D("300"), D("0"), D("300"), D("300")),
        ]

    def test_totais(self, logado, trimestre):
        totais = logado.get(url(), PERIODO).context["totais"]

        assert (totais["faturado"], totais["recebido"], totais["em_aberto"], totais["em_atraso"]) == (
            D("1100"), D("400"), D("700"), D("700"))

    def test_a_tela_mostra_os_valores_e_o_grafico(self, logado, trimestre):
        html = logado.get(url(), PERIODO).content.decode()

        assert "R$ 1.100,00" in html and "R$ 700,00" in html
        assert 'data-mes="2025-10"' in html and "Faturado" in html and "Em aberto" in html

    def test_mes_sem_movimento_aparece_zerado(self, logado, trimestre):
        resposta = logado.get(url(), {"de": "2025-09", "ate": "2025-12"})

        assert tabela(resposta)[-1] == (date(2025, 12, 1), D("0"), D("0"), D("0"), D("0"))

    def test_pagamentos_multiplos_nao_duplicam_o_faturado(self, logado, professor, aluno):
        m = mensalidade(aluno, "300.00", date(2025, 9, 1), date(2025, 9, 10))
        pagar(m, "100.00")
        pagar(m, "50.00")

        linha = tabela(logado.get(url(), {"de": "2025-09", "ate": "2025-09"}))[0]

        assert linha[1:] == (D("300"), D("150"), D("150"), D("150"))

    def test_em_atraso_ignora_o_que_ainda_nao_venceu(self, professor, aluno):
        mensalidade(aluno, "300.00", mes(0), dias(10))

        linhas, _ = servicos.relatorio_financeiro(professor, mes(0), mes(0))

        assert linhas[0]["em_aberto"] == D("300") and linhas[0]["em_atraso"] == D("0")

    def test_em_atraso_usa_a_data_de_referencia(self, professor, aluno):
        mensalidade(aluno, "300.00", date(2025, 9, 1), date(2025, 9, 10))

        antes, _ = servicos.relatorio_financeiro(professor, date(2025, 9, 1), date(2025, 9, 1), hoje=date(2025, 9, 10))
        depois, _ = servicos.relatorio_financeiro(professor, date(2025, 9, 1), date(2025, 9, 1), hoje=date(2025, 9, 11))

        assert antes[0]["em_atraso"] == D("0") and depois[0]["em_atraso"] == D("300")

    def test_isolamento_entre_professores(self, logado, trimestre, aluno_do_outro):
        mensalidade(aluno_do_outro, "999.00", date(2025, 10, 1), date(2025, 10, 10))

        assert tabela(logado.get(url(), PERIODO))[1][1] == D("500")

    def test_sem_filtro_mostra_os_ultimos_tres_meses(self, logado, db):
        linhas = logado.get(url()).context["linhas"]

        assert [l["competencia"] for l in linhas] == [mes(-2), mes(-1), mes(0)]

    def test_exige_login(self, client, db):
        assert client.get(url()).status_code == 302


class TestPeriodo:
    def test_mes_final_antes_do_inicial(self, logado, db):
        resposta = logado.get(url(), {"de": "2025-11", "ate": "2025-09"})

        assert "O mês final não pode ser anterior ao mês inicial." in resposta.context["form"].errors["ate"]
        assert resposta.status_code == 200

    def test_limite_de_36_meses(self, logado, db):
        resposta = logado.get(url(), {"de": "2020-01", "ate": "2026-01"})

        assert "ate" in resposta.context["form"].errors
        assert len(resposta.context["linhas"]) == 3  # volta ao padrão

    def test_exatamente_36_meses_e_aceito(self, logado, db):
        resposta = logado.get(url(), {"de": "2023-01", "ate": "2025-12"})

        assert not resposta.context["form"].errors and len(resposta.context["linhas"]) == 36

    def test_mes_invalido(self, logado, db):
        resposta = logado.get(url(), {"de": "2025-13"})

        assert "de" in resposta.context["form"].errors

    def test_meses_entre_atravessa_o_ano(self):
        assert servicos.meses_entre(date(2025, 11, 1), date(2026, 2, 1)) == [
            date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]


class TestCaRfin02DetalhePorAluno:
    def test_cenario_abrir_o_detalhamento_de_outubro(self, logado, trimestre):
        resposta = logado.get(reverse("relatorios:financeiro_detalhe", args=[2025, 10]))

        assert [(l["aluno"].nome, l["faturado"], l["recebido"], l["em_aberto"], l["em_atraso"])
                for l in resposta.context["linhas"]] == [
            ("Bruno", D("200"), D("0"), D("200"), D("200")),
            ("Maria Silva", D("300"), D("100"), D("200"), D("200")),
        ]
        assert resposta.context["totais"]["faturado"] == D("500")

    def test_o_detalhe_fecha_com_a_linha_do_mes(self, logado, trimestre):
        mensal = tabela(logado.get(url(), PERIODO))[1]
        totais = logado.get(reverse("relatorios:financeiro_detalhe", args=[2025, 10])).context["totais"]

        assert (totais["faturado"], totais["recebido"], totais["em_aberto"], totais["em_atraso"]) == mensal[1:]

    def test_a_tela_do_relatorio_tem_o_link_por_aluno(self, logado, trimestre):
        html = logado.get(url(), PERIODO).content.decode()

        assert reverse("relatorios:financeiro_detalhe", args=[2025, 10]) in html

    def test_mes_sem_mensalidades(self, logado, db):
        resposta = logado.get(reverse("relatorios:financeiro_detalhe", args=[2025, 1]))

        assert resposta.context["linhas"] == []
        assert "Nenhuma mensalidade nesta competência" in resposta.content.decode()

    def test_mes_invalido_da_404(self, logado, db):
        assert logado.get(reverse("relatorios:financeiro_detalhe", args=[2025, 13])).status_code == 404

    def test_nao_mostra_alunos_de_outro_professor(self, logado, trimestre, aluno_do_outro):
        mensalidade(aluno_do_outro, "999.00", date(2025, 10, 1), date(2025, 10, 10))

        nomes = [l["aluno"].nome for l in logado.get(reverse("relatorios:financeiro_detalhe", args=[2025, 10])).context["linhas"]]

        assert "Aluno Alheio" not in nomes

    def test_exige_login(self, client, db):
        assert client.get(reverse("relatorios:financeiro_detalhe", args=[2025, 10])).status_code == 302


class TestCaRfin03ConsistenciaComOPainel:
    def test_faturado_e_pendente_do_mes_atual_sao_os_do_painel(self, logado, professor, aluno):
        bruno = criar_aluno(professor, nome="Bruno", cpf="22222222222")
        pagar(mensalidade(aluno, "400.00", mes(0), dias(5)), "150.00")
        mensalidade(bruno, "350.00", mes(0), dias(8))
        pagar(mensalidade(criar_aluno(professor, nome="Carla", cpf="33333333333"), "200.00", mes(0), dias(3)), "200.00")

        painel = logado.get(reverse("dashboard:index")).context
        linha = logado.get(url(), {"de": f"{mes(0):%Y-%m}", "ate": f"{mes(0):%Y-%m}"}).context["linhas"][0]

        assert linha["faturado"] == painel["faturamento_gerado"] == D("950")
        assert linha["em_aberto"] == painel["valor_pendente"] == D("600")

    def test_o_recebido_bate_com_a_api_do_painel(self, logado, aluno):
        pagar(mensalidade(aluno, "400.00", mes(0), dias(5)), "150.00")
        pagar(mensalidade(criar_aluno(aluno.professor, nome="Bruno", cpf="22222222222"), "100.00", mes(0), dias(5)), "40.00")

        api = logado.get("/api/dashboard/estatisticas/", {"competencia": f"{mes(0):%Y-%m}"}).json()
        linha = logado.get(url(), {"de": f"{mes(0):%Y-%m}", "ate": f"{mes(0):%Y-%m}"}).context["linhas"][0]

        assert D(api["valor_total_pago"]) == linha["recebido"] == D("190")
        assert D(api["faturamento_gerado"]) == linha["faturado"]
        assert D(api["valor_pendente"]) == linha["em_aberto"]


class TestCsv:
    def test_csv_mensal_com_total(self, logado, trimestre):
        resposta = logado.get(url(), {**PERIODO, "formato": "csv"})

        assert linhas_csv(resposta) == [
            ["Competência", "Faturado (R$)", "Recebido (R$)", "Em aberto (R$)", "Em atraso (R$)"],
            ["09/2025", "300,00", "300,00", "0,00", "0,00"],
            ["10/2025", "500,00", "100,00", "400,00", "400,00"],
            ["11/2025", "300,00", "0,00", "300,00", "300,00"],
            ["Total", "1100,00", "400,00", "700,00", "700,00"],
        ]
        assert "relatorio-financeiro-202509-202511.csv" in resposta["Content-Disposition"]

    def test_csv_do_detalhe_por_aluno(self, logado, trimestre):
        resposta = logado.get(reverse("relatorios:financeiro_detalhe", args=[2025, 10]), {"formato": "csv"})

        assert linhas_csv(resposta) == [
            ["Aluno", "Faturado (R$)", "Recebido (R$)", "Em aberto (R$)", "Em atraso (R$)"],
            ["Bruno", "200,00", "0,00", "200,00", "200,00"],
            ["Maria Silva", "300,00", "100,00", "200,00", "200,00"],
            ["Total", "500,00", "100,00", "400,00", "400,00"],
        ]

    def test_o_link_leva_o_periodo(self, logado, trimestre):
        link = logado.get(url(), PERIODO).context["csv_url"]

        assert "de=2025-09" in link and "ate=2025-11" in link and "formato=csv" in link
