"""US-30347 — Atualizar informações da mensalidade (CA-MEN-02, CA-MEN-03)."""
from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno  # noqa: F401
from financeiro import servicos
from financeiro.apoio_s3 import dias, mensalidade, mes, pagar
from financeiro.models import Mensalidade


def url(m):
    return reverse("financeiro:editar", args=[m.pk])


def dados(valor="350.00", vencimento=None, observacoes=""):
    return {"valor_total": valor, "data_vencimento": (vencimento or dias(5)).isoformat(), "observacoes": observacoes}


def lancar(aluno, valor="400.00", vencimento=None, competencia=None):
    """Mensalidade criada pelo serviço (o saldo devedor do aluno já acompanha)."""
    return servicos.criar_mensalidade(
        aluno=aluno, competencia=competencia or mes(0), valor_total=Decimal(valor),
        data_vencimento=vencimento or dias(10),
    )


def saldo(aluno):
    aluno.refresh_from_db()
    return aluno.saldo_devedor


class TestCenarioAjustarValorPorAcordo:
    def test_altera_valor_e_vencimento_e_avisa(self, logado, aluno):
        m = lancar(aluno)

        resposta = logado.post(url(m), dados(valor="350.00", vencimento=dias(7)), follow=True)

        assert "Mensalidade atualizada" in resposta.content.decode()
        m.refresh_from_db()
        assert (m.valor_total, m.data_vencimento) == (Decimal("350.00"), dias(7))
        assert m.status == Mensalidade.Status.PENDENTE

    def test_a_tela_vem_preenchida_com_os_dados_atuais(self, logado, aluno):
        m = lancar(aluno, valor="400.00", vencimento=dias(9))

        html = logado.get(url(m)).content.decode()

        assert 'value="400.00"' in html and f'value="{dias(9).isoformat()}"' in html

    def test_a_competencia_nao_muda(self, logado, aluno):
        m = lancar(aluno)
        antes = m.competencia

        logado.post(url(m), dados())

        m.refresh_from_db()
        assert m.competencia == antes

    def test_observacoes_atualizadas(self, logado, aluno):
        m = lancar(aluno)

        logado.post(url(m), dados(observacoes=" acordo com a mãe "))

        m.refresh_from_db()
        assert m.observacoes == "acordo com a mãe"


class TestSaldoDevedorAcompanha:
    def test_reduzir_o_valor_reduz_o_saldo(self, logado, aluno):
        m = lancar(aluno, valor="400.00")
        assert saldo(aluno) == Decimal("400.00")

        logado.post(url(m), dados(valor="350.00"))

        assert saldo(aluno) == Decimal("350.00")

    def test_aumentar_o_valor_aumenta_o_saldo(self, logado, aluno):
        m = lancar(aluno, valor="400.00")

        logado.post(url(m), dados(valor="500.00"))

        assert saldo(aluno) == Decimal("500.00")

    def test_com_pagamento_parcial_o_saldo_e_o_que_falta_pagar(self, logado, aluno):
        m = lancar(aluno, valor="400.00")
        pagar(m, "150.00")
        assert saldo(aluno) == Decimal("250.00")

        logado.post(url(m), dados(valor="350.00"))

        assert saldo(aluno) == Decimal("200.00")  # 350 - 150 já pagos

    def test_so_mexe_no_saldo_do_proprio_aluno(self, logado, professor, aluno):
        outra = criar_aluno(professor, nome="Bruno", cpf="22222222222")
        lancar(outra, valor="100.00")
        m = lancar(aluno, valor="400.00")

        logado.post(url(m), dados(valor="350.00"))

        assert saldo(outra) == Decimal("100.00")

    def test_outras_mensalidades_do_aluno_continuam_somadas(self, logado, aluno):
        lancar(aluno, valor="200.00", competencia=mes(-1))
        m = lancar(aluno, valor="400.00", competencia=mes(0))

        logado.post(url(m), dados(valor="350.00"))

        assert saldo(aluno) == Decimal("550.00")


class TestCaMen02MensalidadePagaNaoEdita:
    @pytest.fixture
    def paga(self, aluno):
        m = lancar(aluno, valor="300.00")
        pagar(m, "300.00")
        m.refresh_from_db()
        assert m.status == Mensalidade.Status.PAGO
        return m

    def test_cenario_abrir_a_edicao_de_paga_avisa_e_volta_para_a_lista(self, logado, paga):
        resposta = logado.get(url(paga), follow=True)

        assert resposta.redirect_chain[-1][0] == reverse("financeiro:mensalidades")
        assert "Mensalidades pagas não podem ser alteradas" in resposta.content.decode()

    def test_enviar_a_edicao_de_paga_nao_altera_nada(self, logado, paga):
        resposta = logado.post(url(paga), dados(valor="999.00"), follow=True)

        assert "Mensalidades pagas não podem ser alteradas" in resposta.content.decode()
        paga.refresh_from_db()
        assert paga.valor_total == Decimal("300.00")

    def test_o_servico_tambem_recusa(self, paga):
        with pytest.raises(ValidationError) as erro:
            servicos.atualizar_mensalidade(paga, valor_total=Decimal("999.00"), data_vencimento=dias(5))

        assert servicos.MSG_PAGA in erro.value.messages
        paga.refresh_from_db()
        assert paga.valor_total == Decimal("300.00")

    def test_a_lista_nao_oferece_editar_para_paga(self, logado, paga):
        html = logado.get(reverse("financeiro:mensalidades")).content.decode()

        assert url(paga) not in html


class TestCaMen03ValorMinimo:
    @pytest.fixture
    def parcial(self, aluno):
        m = lancar(aluno, valor="300.00")
        pagar(m, "150.00")
        return m

    def test_cenario_valor_menor_que_o_ja_pago_e_recusado(self, logado, parcial):
        resposta = logado.post(url(parcial), dados(valor="100.00"))

        assert resposta.status_code == 200
        assert servicos.MSG_ABAIXO_DO_PAGO in resposta.context["form"].errors["valor_total"]
        assert "O valor não pode ser menor que o já pago" in resposta.content.decode()
        parcial.refresh_from_db()
        assert parcial.valor_total == Decimal("300.00")

    def test_recusar_nao_mexe_no_saldo_do_aluno(self, logado, aluno, parcial):
        logado.post(url(parcial), dados(valor="100.00"))

        assert saldo(aluno) == Decimal("150.00")

    def test_um_centavo_abaixo_do_pago_e_recusado(self, logado, parcial):
        resposta = logado.post(url(parcial), dados(valor="149.99"))

        assert resposta.status_code == 200

    def test_valor_igual_ao_ja_pago_e_aceito_e_quita_a_mensalidade(self, logado, aluno, parcial):
        resposta = logado.post(url(parcial), dados(valor="150.00"))

        assert resposta.status_code == 302
        parcial.refresh_from_db()
        assert parcial.status == Mensalidade.Status.PAGO
        assert saldo(aluno) == Decimal("0.00")

    @pytest.mark.parametrize("valor", ["0", "-10"])
    def test_valor_precisa_ser_maior_que_zero(self, logado, parcial, valor):
        resposta = logado.post(url(parcial), dados(valor=valor))

        assert servicos.MSG_VALOR in resposta.context["form"].errors["valor_total"]


class TestStatusAcompanhaOVencimento:
    def test_vencimento_no_passado_deixa_vencida(self, logado, aluno):
        m = lancar(aluno)

        logado.post(url(m), dados(vencimento=dias(-3)))

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.VENCIDO

    def test_vencimento_no_futuro_tira_de_vencida(self, logado, aluno):
        m = lancar(aluno, vencimento=dias(-20))
        servicos.marcar_vencidas(aluno.professor)
        m.refresh_from_db()
        assert m.status == Mensalidade.Status.VENCIDO

        logado.post(url(m), dados(vencimento=dias(15)))

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.PENDENTE

    def test_vencimento_hoje_nao_e_atraso(self, logado, aluno):
        m = lancar(aluno)

        logado.post(url(m), dados(vencimento=dias(0)))

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.PENDENTE


class TestSegurancaEValidacao:
    def test_mensalidade_de_outro_professor_da_404(self, logado, aluno_do_outro):
        m = mensalidade(aluno_do_outro)

        assert logado.get(url(m)).status_code == 404
        assert logado.post(url(m), dados()).status_code == 404
        m.refresh_from_db()
        assert m.valor_total == Decimal("300.00")

    def test_exige_login(self, client, aluno):
        m = mensalidade(aluno)

        resposta = client.get(url(m))

        assert resposta.status_code == 302 and "/login/" in resposta.url

    def test_post_vazio_mostra_os_erros(self, logado, aluno):
        m = lancar(aluno)

        resposta = logado.post(url(m), {})

        assert resposta.status_code == 200
        assert {"valor_total", "data_vencimento"} <= set(resposta.context["form"].errors)

    def test_data_invalida(self, logado, aluno):
        m = lancar(aluno)

        resposta = logado.post(url(m), {"valor_total": "350.00", "data_vencimento": "31/02/2026"})

        assert "data_vencimento" in resposta.context["form"].errors
        m.refresh_from_db()
        assert m.valor_total == Decimal("400.00")

    def test_o_servico_atualiza_tambem_o_objeto_recebido(self, aluno):
        m = lancar(aluno)

        servicos.atualizar_mensalidade(m, valor_total=Decimal("350.00"), data_vencimento=date(2027, 1, 5))

        assert (m.valor_total, m.data_vencimento) == (Decimal("350.00"), date(2027, 1, 5))
