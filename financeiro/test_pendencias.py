"""US-30351 — Consultar pendências financeiras (CA-INA-03)."""
from decimal import Decimal

import pytest
from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno  # noqa: F401
from financeiro import servicos
from financeiro.apoio_s3 import dias, mensalidade, mes, pagar
from financeiro.models import Mensalidade


def url():
    return reverse("financeiro:pendencias")


@pytest.fixture
def tres(professor, aluno):
    """2 mensalidades no prazo (R$ 400 e R$ 350) e 1 vencida (R$ 400): R$ 1.150,00 no total."""
    bruno = criar_aluno(professor, nome="Bruno", cpf="22222222222")
    return {
        "prazo_1": mensalidade(aluno, valor="400.00", competencia=mes(0), vencimento=dias(5)),
        "prazo_2": mensalidade(bruno, valor="350.00", competencia=mes(0), vencimento=dias(10)),
        "vencida": mensalidade(aluno, valor="400.00", competencia=mes(-1), vencimento=dias(-10)),
    }


def itens(resposta):
    return list(resposta.context["itens"])


class TestCenarioVerOQueFaltaReceber:
    def test_lista_as_tres_com_o_total_a_receber(self, logado, tres):
        resposta = logado.get(url())

        assert itens(resposta) == [tres["vencida"], tres["prazo_1"], tres["prazo_2"]]  # vence antes, primeiro
        assert resposta.context["total"] == Decimal("1150.00")
        assert "R$ 1.150,00" in resposta.content.decode()

    def test_mostra_aluno_vencimento_e_situacao(self, logado, tres):
        html = logado.get(url()).content.decode()

        assert "Maria Silva" in html and "Bruno" in html
        assert tres["vencida"].data_vencimento.strftime("%d/%m/%Y") in html
        assert "Vencida" in html and "Pendente" in html

    def test_a_vencida_e_marcada_automaticamente(self, logado, tres):
        assert tres["vencida"].status == Mensalidade.Status.PENDENTE

        logado.get(url())

        tres["vencida"].refresh_from_db()
        assert tres["vencida"].status == Mensalidade.Status.VENCIDO


class TestCenarioSomenteVencidas:
    def test_filtra_so_a_vencida(self, logado, tres):
        resposta = logado.get(url(), {"situacao": "VENCIDO"})

        assert itens(resposta) == [tres["vencida"]]
        assert resposta.context["total"] == Decimal("400.00")

    def test_filtra_so_as_no_prazo(self, logado, tres):
        resposta = logado.get(url(), {"situacao": "PENDENTE"})

        assert itens(resposta) == [tres["prazo_1"], tres["prazo_2"]]
        assert resposta.context["total"] == Decimal("750.00")

    def test_todas_quando_o_filtro_esta_vazio(self, logado, tres):
        assert len(itens(logado.get(url(), {"situacao": ""}))) == 3

    def test_situacao_invalida_mostra_o_erro_e_lista_todas(self, logado, tres):
        resposta = logado.get(url(), {"situacao": "PAGO"})

        assert "situacao" in resposta.context["form"].errors
        assert len(itens(resposta)) == 3


class TestSaldoEPagas:
    def test_paga_nao_e_pendencia(self, logado, tres):
        pagar(tres["prazo_1"], "400.00")

        resposta = logado.get(url())

        assert tres["prazo_1"] not in itens(resposta)
        assert resposta.context["total"] == Decimal("750.00")

    def test_pagamento_parcial_conta_so_o_que_falta(self, logado, tres):
        pagar(tres["prazo_2"], "100.00")

        resposta = logado.get(url())

        assert resposta.context["total"] == Decimal("1050.00")
        saldos = {m.pk: m.saldo_calculado for m in itens(resposta)}
        assert saldos[tres["prazo_2"].pk] == Decimal("250.00")

    def test_um_pagamento_nao_duplica_a_linha_nem_o_total(self, logado, tres):
        pagar(tres["prazo_2"], "100.00")
        pagar(tres["prazo_2"], "50.00")

        resposta = logado.get(url())

        assert len(itens(resposta)) == 3
        assert resposta.context["total"] == Decimal("1000.00")

    def test_sem_pendencias(self, logado, db):
        resposta = logado.get(url())

        assert itens(resposta) == [] and resposta.context["total"] == Decimal("0.00")
        assert "Nenhuma pendência" in resposta.content.decode()


class TestIsolamentoEAcesso:
    def test_nao_mostra_pendencias_de_outro_professor(self, logado, aluno, aluno_do_outro):
        propria = mensalidade(aluno, valor="100.00")
        mensalidade(aluno_do_outro, valor="900.00", vencimento=dias(-10))

        resposta = logado.get(url())

        assert itens(resposta) == [propria]
        assert resposta.context["total"] == Decimal("100.00")

    def test_so_marca_as_vencidas_do_proprio_professor(self, logado, aluno_do_outro):
        alheia = mensalidade(aluno_do_outro, vencimento=dias(-10))

        logado.get(url())

        alheia.refresh_from_db()
        assert alheia.status == Mensalidade.Status.PENDENTE

    def test_exige_login(self, client, db):
        resposta = client.get(url())

        assert resposta.status_code == 302 and "/login/" in resposta.url

    def test_o_servico_devolve_itens_e_total(self, professor, tres):
        lista, total = servicos.pendencias(professor)

        assert len(lista) == 3 and total == Decimal("1150.00")
