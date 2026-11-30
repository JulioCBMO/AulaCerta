"""US-30352 — Relatório de alunos cadastrados (CA-RALU-01, CA-RALU-02)."""
from django.urls import reverse

import pytest

from agenda.apoio_s3 import aluno_do_outro, com_contrato, criar_aluno  # noqa: F401
from alunos.models import Aluno
from relatorios.apoio import linhas_csv


def url():
    return reverse("relatorios:alunos")


@pytest.fixture
def sete(professor):
    """5 alunos ativos e 2 inativos; os dois primeiros ativos têm contrato vigente."""
    ativos = [
        criar_aluno(professor, nome=f"Ativo {i}", cpf=f"1000000000{i}", disciplina="Matemática", serie_nivel="9º ano")
        for i in range(5)
    ]
    inativos = [
        criar_aluno(professor, nome=f"Inativo {i}", cpf=f"2000000000{i}", situacao=Aluno.Situacao.INATIVO)
        for i in range(2)
    ]
    com_contrato(ativos[0], valor="400.00")
    com_contrato(ativos[1], valor="1250.50")
    return ativos, inativos


class TestCaRalu01Relatorio:
    def test_cenario_cinco_ativos(self, logado, sete):
        resposta = logado.get(url(), {"situacao": "ATIVO"})

        assert [l["nome"] for l in resposta.context["linhas"]] == [f"Ativo {i}" for i in range(5)]

    def test_mostra_disciplina_serie_e_contrato_vigente(self, logado, sete):
        html = logado.get(url(), {"situacao": "ATIVO"}).content.decode()

        assert "Matemática" in html and "9º ano" in html
        assert "Mensalidade fixa" in html
        assert "R$ 400,00" in html and "R$ 1.250,50" in html
        assert "Sem contrato vigente" in html

    def test_sem_filtro_mostra_todos(self, logado, sete):
        assert len(logado.get(url()).context["linhas"]) == 7

    def test_so_inativos(self, logado, sete):
        nomes = [l["nome"] for l in logado.get(url(), {"situacao": "INATIVO"}).context["linhas"]]

        assert nomes == ["Inativo 0", "Inativo 1"]

    def test_situacao_invalida_mostra_erro_e_lista_todos(self, logado, sete):
        resposta = logado.get(url(), {"situacao": "XX"})

        assert "situacao" in resposta.context["form"].errors
        assert len(resposta.context["linhas"]) == 7

    def test_contrato_encerrado_nao_aparece_como_vigente(self, logado, sete):
        from contratos import servicos
        from datetime import date

        contrato = sete[0][0].contratos.get()
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 6, 1), motivo="Mudança")

        linha = logado.get(url(), {"situacao": "ATIVO"}).context["linhas"][0]

        assert linha["contrato"] is None and linha["valor"] is None

    def test_nao_mostra_alunos_de_outro_professor(self, logado, sete, aluno_do_outro):
        assert len(logado.get(url()).context["linhas"]) == 7

    def test_exige_login(self, client, db):
        resposta = client.get(url())

        assert resposta.status_code == 302 and "/login/" in resposta.url


class TestCaRalu02ExportarCsv:
    def test_cenario_o_csv_traz_os_mesmos_cinco_alunos_e_colunas(self, logado, sete):
        resposta = logado.get(url(), {"situacao": "ATIVO", "formato": "csv"})

        assert resposta.status_code == 200
        assert resposta["Content-Type"].startswith("text/csv")
        assert "attachment" in resposta["Content-Disposition"]
        linhas = linhas_csv(resposta)
        assert linhas[0] == ["Nome", "Disciplina", "Série/nível", "Situação", "Modalidade do contrato", "Valor do contrato (R$)"]
        assert [l[0] for l in linhas[1:]] == [f"Ativo {i}" for i in range(5)]
        assert linhas[1][5] == "400,00" and linhas[2][5] == "1250,50" and linhas[3][5] == ""

    def test_o_link_do_botao_leva_os_filtros(self, logado, sete):
        resposta = logado.get(url(), {"situacao": "INATIVO"})

        link = resposta.context["csv_url"]
        assert "situacao=INATIVO" in link and "formato=csv" in link

    def test_o_csv_respeita_o_filtro(self, logado, sete):
        linhas = linhas_csv(logado.get(url(), {"situacao": "INATIVO", "formato": "csv"}))

        assert len(linhas) == 3

    def test_nome_que_parece_formula_sai_protegido(self, logado, professor):
        criar_aluno(professor, nome="=HYPERLINK(\"http://x\")", cpf="99999999999")

        linhas = linhas_csv(logado.get(url(), {"formato": "csv"}))

        assert linhas[1][0].startswith("'=")

    def test_o_csv_tambem_exige_login(self, client, db):
        resposta = client.get(url(), {"formato": "csv"})

        assert resposta.status_code == 302
