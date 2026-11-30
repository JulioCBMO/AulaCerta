"""US-30345 — Consultar pagamentos registrados (CA-PAG-03)."""
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno  # noqa: F401
from financeiro.apoio_s3 import mensalidade
from financeiro.models import Pagamento


def url():
    return reverse("financeiro:pagamentos")


def pagamento(mensalidade, valor, dia, forma=Pagamento.FormaPagamento.PIX):
    return Pagamento.objects.create(
        mensalidade=mensalidade, valor_pago=Decimal(valor), data_pagamento=dia, forma_pagamento=forma,
    )


def lista(resposta):
    return list(resposta.context["pagamentos"])


@pytest.fixture
def novembro(professor, aluno):
    """3 pagamentos em novembro (R$ 950,00) e 1 em outubro; Maria tem 2 deles, Bruno 2."""
    bruno = criar_aluno(professor, nome="Bruno", cpf="22222222222")
    m_maria = mensalidade(aluno, competencia=date(2026, 11, 1))
    m_bruno = mensalidade(bruno, competencia=date(2026, 11, 1))
    return {
        "maria": aluno, "bruno": bruno,
        "p1": pagamento(m_maria, "400.00", date(2026, 11, 3)),
        "p2": pagamento(m_bruno, "350.00", date(2026, 11, 15), Pagamento.FormaPagamento.DINHEIRO),
        "p3": pagamento(m_maria, "200.00", date(2026, 11, 30)),
        "fora": pagamento(m_bruno, "999.00", date(2026, 10, 31)),
    }


class TestCenarioPagamentosDoMes:
    def test_filtra_novembro_e_soma_o_total(self, logado, novembro):
        resposta = logado.get(url(), {"de": "2026-11-01", "ate": "2026-11-30"})

        assert lista(resposta) == [novembro["p3"], novembro["p2"], novembro["p1"]]  # mais recente primeiro
        assert resposta.context["total"] == Decimal("950.00")
        assert "R$ 950,00" in resposta.content.decode()

    def test_mostra_data_aluno_valor_e_forma(self, logado, novembro):
        html = logado.get(url(), {"de": "2026-11-15", "ate": "2026-11-15"}).content.decode()

        assert "15/11/2026" in html and "Bruno" in html and "R$ 350,00" in html and "Dinheiro" in html

    def test_sem_filtro_mostra_todos_com_o_total_geral(self, logado, novembro):
        resposta = logado.get(url())

        assert len(lista(resposta)) == 4
        assert resposta.context["total"] == Decimal("1949.00")

    def test_sem_pagamentos(self, logado, db):
        resposta = logado.get(url())

        assert lista(resposta) == []
        assert resposta.context["total"] == Decimal("0.00")
        html = resposta.content.decode()
        assert "Nenhum pagamento encontrado" in html and "R$ 0,00" in html


class TestCenarioFiltrarPorAluno:
    def test_so_os_pagamentos_da_aluna(self, logado, novembro):
        resposta = logado.get(url(), {"aluno": novembro["maria"].pk})

        assert lista(resposta) == [novembro["p3"], novembro["p1"]]
        assert resposta.context["total"] == Decimal("600.00")

    def test_aluno_e_periodo_juntos(self, logado, novembro):
        resposta = logado.get(url(), {"aluno": novembro["bruno"].pk, "de": "2026-11-01", "ate": "2026-11-30"})

        assert lista(resposta) == [novembro["p2"]]
        assert resposta.context["total"] == Decimal("350.00")

    def test_aluno_de_outro_professor_e_escolha_invalida(self, logado, novembro, aluno_do_outro):
        pagamento(mensalidade(aluno_do_outro), "777.00", date(2026, 11, 5))

        resposta = logado.get(url(), {"aluno": aluno_do_outro.pk})

        assert "aluno" in resposta.context["form"].errors
        assert all(p.mensalidade.aluno.professor_id == novembro["maria"].professor_id for p in lista(resposta))


class TestPeriodo:
    @pytest.mark.parametrize("de, ate, esperados", [
        ("2026-11-03", "2026-11-03", ["p1"]),            # a data inicial é inclusive
        ("2026-11-30", "2026-11-30", ["p3"]),            # a data final é inclusive
        ("2026-11-04", "2026-11-29", ["p2"]),
        ("2026-11-01", "", ["p3", "p2", "p1"]),          # só o início
        ("", "2026-10-31", ["fora"]),                    # só o fim
    ])
    def test_bordas_inclusivas(self, logado, novembro, de, ate, esperados):
        resposta = logado.get(url(), {"de": de, "ate": ate})

        assert lista(resposta) == [novembro[chave] for chave in esperados]

    def test_periodo_invertido_mostra_o_erro_e_nao_filtra_por_data(self, logado, novembro):
        resposta = logado.get(url(), {"de": "2026-11-30", "ate": "2026-11-01"})

        assert "A data final não pode ser anterior à data inicial." in resposta.context["form"].errors["ate"]
        assert len(lista(resposta)) == 4

    def test_data_invalida(self, logado, novembro):
        resposta = logado.get(url(), {"de": "31/02/2026"})

        assert "de" in resposta.context["form"].errors
        assert len(lista(resposta)) == 4


class TestIsolamentoEAcesso:
    def test_nao_mostra_pagamentos_de_outro_professor(self, logado, aluno, aluno_do_outro):
        propria = pagamento(mensalidade(aluno), "100.00", date(2026, 11, 2))
        pagamento(mensalidade(aluno_do_outro), "500.00", date(2026, 11, 2))

        resposta = logado.get(url())

        assert lista(resposta) == [propria]
        assert resposta.context["total"] == Decimal("100.00")

    def test_exige_login(self, client, db):
        resposta = client.get(url())

        assert resposta.status_code == 302 and "/login/" in resposta.url

    def test_o_menu_lateral_tem_pagamentos_e_pendencias(self, logado, db):
        html = logado.get(reverse("alunos:listar")).content.decode()

        assert url() in html and reverse("financeiro:pendencias") in html
