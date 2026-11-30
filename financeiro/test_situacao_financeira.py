"""US-30349 — Visualizar situação financeira do aluno (CA-HFIN-02)."""
from decimal import Decimal

from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno  # noqa: F401
from financeiro import servicos
from financeiro.apoio_s3 import dias, mensalidade, mes, pagar
from financeiro.models import Mensalidade


def ficha(logado, aluno):
    return logado.get(reverse("alunos:detalhe", args=[aluno.pk]))


class TestCenarios:
    def test_inadimplente_com_mensalidade_vencida_ha_10_dias(self, logado, aluno):
        mensalidade(aluno, valor="300.00", vencimento=dias(-10))

        resposta = ficha(logado, aluno)

        assert resposta.context["situacao_financeira"] == {
            "situacao": servicos.INADIMPLENTE, "total_em_aberto": Decimal("300.00"),
        }
        html = resposta.content.decode()
        assert "Inadimplente" in html and "R$ 300,00" in html

    def test_em_dia_quando_tudo_esta_pago(self, logado, aluno):
        pagar(mensalidade(aluno, competencia=mes(-1), vencimento=dias(-20)), "300.00")
        pagar(mensalidade(aluno, competencia=mes(0), vencimento=dias(-2)), "300.00")

        resposta = ficha(logado, aluno)

        assert resposta.context["situacao_financeira"]["situacao"] == servicos.EM_DIA
        assert resposta.context["situacao_financeira"]["total_em_aberto"] == Decimal("0.00")
        assert "Em dia" in resposta.content.decode()

    def test_pendente_quando_tem_em_aberto_ainda_no_prazo(self, logado, aluno):
        mensalidade(aluno, valor="300.00", vencimento=dias(5))

        resposta = ficha(logado, aluno)

        assert resposta.context["situacao_financeira"]["situacao"] == servicos.PENDENTE
        assert "Pendente" in resposta.content.decode()

    def test_aluno_sem_nenhuma_mensalidade_esta_em_dia(self, logado, aluno):
        assert ficha(logado, aluno).context["situacao_financeira"]["situacao"] == servicos.EM_DIA


class TestFronteiraDosCincoDias:
    def test_vencida_ha_exatamente_5_dias_ainda_e_pendente(self, aluno):
        mensalidade(aluno, vencimento=dias(-5))

        assert servicos.situacao_financeira(aluno)["situacao"] == servicos.PENDENTE

    def test_vencida_ha_6_dias_e_inadimplente(self, aluno):
        mensalidade(aluno, vencimento=dias(-6))

        assert servicos.situacao_financeira(aluno)["situacao"] == servicos.INADIMPLENTE

    def test_vencida_ha_1_dia_e_pendente(self, aluno):
        mensalidade(aluno, vencimento=dias(-1))

        assert servicos.situacao_financeira(aluno)["situacao"] == servicos.PENDENTE

    def test_a_mesma_regra_da_tela_de_inadimplentes(self, logado, professor, aluno):
        mensalidade(aluno, vencimento=dias(-6))

        inadimplentes = logado.get(reverse("financeiro:inadimplentes")).context["inadimplentes"]

        assert [i["aluno"] for i in inadimplentes] == [aluno]
        assert servicos.situacao_financeira(aluno)["situacao"] == servicos.INADIMPLENTE


class TestTotalEmAberto:
    def test_soma_as_mensalidades_em_aberto(self, aluno):
        mensalidade(aluno, valor="300.00", competencia=mes(-1), vencimento=dias(-30))
        mensalidade(aluno, valor="200.00", competencia=mes(0), vencimento=dias(5))

        assert servicos.situacao_financeira(aluno)["total_em_aberto"] == Decimal("500.00")

    def test_desconta_o_pagamento_parcial(self, aluno):
        m = mensalidade(aluno, valor="300.00", vencimento=dias(-10))
        pagar(m, "120.00")

        resposta = servicos.situacao_financeira(aluno)

        assert resposta["total_em_aberto"] == Decimal("180.00")
        assert resposta["situacao"] == servicos.INADIMPLENTE  # parcial não tira do atraso

    def test_mensalidade_paga_atrasada_nao_conta(self, aluno):
        m = mensalidade(aluno, valor="300.00", vencimento=dias(-30))
        pagar(m, "300.00")

        assert servicos.situacao_financeira(aluno) == {"situacao": servicos.EM_DIA, "total_em_aberto": Decimal("0.00")}

    def test_o_atraso_de_uma_so_ja_basta(self, aluno):
        mensalidade(aluno, competencia=mes(-1), vencimento=dias(-20))
        mensalidade(aluno, competencia=mes(0), vencimento=dias(10))

        assert servicos.situacao_financeira(aluno)["situacao"] == servicos.INADIMPLENTE


class TestIsolamento:
    def test_mensalidades_de_outros_alunos_nao_entram(self, professor, aluno):
        outra = criar_aluno(professor, nome="Bruno", cpf="22222222222")
        mensalidade(outra, vencimento=dias(-30))

        assert servicos.situacao_financeira(aluno)["situacao"] == servicos.EM_DIA

    def test_a_ficha_marca_as_vencidas_antes_de_calcular(self, logado, aluno):
        m = mensalidade(aluno, vencimento=dias(-9))

        ficha(logado, aluno)

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.VENCIDO
