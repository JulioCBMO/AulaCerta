"""US-30348 — Consultar histórico financeiro do aluno (CA-HFIN-01)."""
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno  # noqa: F401
from financeiro import servicos
from financeiro.apoio_s3 import mensalidade, pagar


def url(aluno):
    return reverse("financeiro:historico", args=[aluno.pk])


@pytest.fixture
def maria(aluno):
    """3 mensalidades de R$ 300 e 4 pagamentos: R$ 300 (quita a 1ª), 100, 100 e 50."""
    m1 = mensalidade(aluno, competencia=date(2026, 9, 1), vencimento=date(2026, 9, 10))
    m2 = mensalidade(aluno, competencia=date(2026, 10, 1), vencimento=date(2026, 10, 10))
    m3 = mensalidade(aluno, competencia=date(2026, 11, 1), vencimento=date(2026, 11, 10))
    pagar(m1, "300.00", dia=date(2026, 9, 12))
    pagar(m2, "100.00", dia=date(2026, 10, 12))
    pagar(m2, "100.00", dia=date(2026, 10, 20))
    pagar(m3, "50.00", dia=date(2026, 11, 15))
    return aluno


class TestCaHfin01HistoricoFinanceiro:
    def test_cenario_mensalidades_e_pagamentos_em_ordem_de_data(self, logado, maria):
        eventos = logado.get(url(maria)).context["eventos"]

        assert [(e["data"], e["tipo"]) for e in eventos] == [
            (date(2026, 9, 10), "Mensalidade"), (date(2026, 9, 12), "Pagamento"),
            (date(2026, 10, 10), "Mensalidade"), (date(2026, 10, 12), "Pagamento"),
            (date(2026, 10, 20), "Pagamento"),
            (date(2026, 11, 10), "Mensalidade"), (date(2026, 11, 15), "Pagamento"),
        ]
        assert sum(e["tipo"] == "Mensalidade" for e in eventos) == 3
        assert sum(e["tipo"] == "Pagamento" for e in eventos) == 4

    def test_o_saldo_acumulado_acompanha_cada_linha(self, logado, maria):
        eventos = logado.get(url(maria)).context["eventos"]

        assert [e["saldo"] for e in eventos] == [Decimal(v) for v in ("300", "0", "300", "200", "100", "400", "350")]

    def test_o_saldo_em_aberto_aparece_ao_final(self, logado, maria):
        resposta = logado.get(url(maria))

        assert resposta.context["saldo_final"] == Decimal("350.00")
        assert 'id="saldo-em-aberto">R$ 350,00' in resposta.content.decode()

    def test_cada_linha_mostra_o_valor_cobrado_ou_pago(self, logado, maria):
        html = logado.get(url(maria)).content.decode()

        assert "Mensalidade 09/2026" in html and "Pagamento (Pix) — 10/2026" in html
        assert "R$ 300,00" in html and "R$ 50,00" in html


class TestOrdemNoMesmoDia:
    def test_mensalidade_vem_antes_do_pagamento_do_mesmo_dia(self, aluno):
        m = mensalidade(aluno, valor="200.00", vencimento=date(2026, 11, 10))
        pagar(m, "200.00", dia=date(2026, 11, 10))

        eventos, saldo_final = servicos.historico_financeiro(aluno)

        assert [e["tipo"] for e in eventos] == ["Mensalidade", "Pagamento"]
        assert [e["saldo"] for e in eventos] == [Decimal("200.00"), Decimal("0.00")]  # nunca negativo no meio
        assert saldo_final == Decimal("0.00")

    def test_pagamento_antecipado_vem_antes_da_mensalidade(self, aluno):
        m = mensalidade(aluno, valor="200.00", vencimento=date(2026, 11, 10))
        pagar(m, "200.00", dia=date(2026, 11, 2))

        eventos, _ = servicos.historico_financeiro(aluno)

        assert [e["tipo"] for e in eventos] == ["Pagamento", "Mensalidade"]


class TestSemMovimento:
    def test_aluno_sem_mensalidades(self, logado, aluno):
        resposta = logado.get(url(aluno))

        assert resposta.context["eventos"] == []
        assert resposta.context["saldo_final"] == Decimal("0.00")
        assert "Nenhuma mensalidade ou pagamento registrado" in resposta.content.decode()

    def test_so_mensalidade_sem_pagamento(self, logado, aluno):
        mensalidade(aluno, valor="300.00")

        resposta = logado.get(url(aluno))

        assert resposta.context["saldo_final"] == Decimal("300.00")


class TestIsolamentoEAcesso:
    def test_nao_mistura_com_outros_alunos(self, logado, professor, maria):
        outra = criar_aluno(professor, nome="Bruno", cpf="22222222222")
        pagar(mensalidade(outra, valor="999.00"), "999.00")

        eventos = logado.get(url(maria)).context["eventos"]

        assert len(eventos) == 7

    def test_aluno_de_outro_professor_da_404(self, logado, aluno_do_outro):
        assert logado.get(url(aluno_do_outro)).status_code == 404

    def test_exige_login(self, client, aluno):
        resposta = client.get(url(aluno))

        assert resposta.status_code == 302 and "/login/" in resposta.url

    def test_a_ficha_tem_o_link_do_historico(self, logado, aluno):
        html = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()

        assert url(aluno) in html and "Histórico financeiro" in html
