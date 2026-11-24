"""US-30330 — Renovar contrato do aluno (CA-CON-06/07)."""
from datetime import date
from decimal import Decimal
from unittest import mock

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from contratos import servicos
from contratos.models import ContratoVigencia


def url(contrato):
    return reverse("contratos:renovar", args=[contrato.pk])


def renovacao(valor="450.00", inicio="2026-12-01"):
    return {"valor": valor, "data_inicio": inicio}


def periodos(contrato):
    return [(v.valor, v.data_inicio, v.data_fim) for v in contrato.vigencias.order_by("data_inicio")]


class TestCaCon06Renovar:
    def test_a_tela_vem_com_o_valor_atual_sugerido(self, logado, contrato):
        html = logado.get(url(contrato)).content.decode()

        assert 'value="400.00"' in html

    def test_cenario_renovar_com_novo_valor_a_partir_de_01_12(self, logado, contrato):
        resposta = logado.post(url(contrato), renovacao())

        assert resposta.status_code == 302
        assert periodos(contrato) == [
            (Decimal("400.00"), date(2026, 9, 1), date(2026, 11, 30)),  # fecha no dia anterior
            (Decimal("450.00"), date(2026, 12, 1), None),               # a nova fica em aberto
        ]
        assert contrato.valor_atual == Decimal("450.00")
        assert "Contrato renovado" in logado.get(resposta.url).content.decode()

    def test_o_contrato_continua_vigente_e_unico(self, logado, contrato):
        logado.post(url(contrato), renovacao())

        contrato.refresh_from_db()
        assert contrato.situacao == "VIGENTE"
        assert contrato.vigencias.filter(data_fim__isnull=True).count() == 1

    def test_renovacoes_em_sequencia_mantem_o_historico_sem_buracos(self, logado, contrato):
        logado.post(url(contrato), renovacao("450", "2026-12-01"))
        logado.post(url(contrato), renovacao("500", "2027-03-15"))

        assert periodos(contrato) == [
            (Decimal("400.00"), date(2026, 9, 1), date(2026, 11, 30)),
            (Decimal("450.00"), date(2026, 12, 1), date(2027, 3, 14)),
            (Decimal("500.00"), date(2027, 3, 15), None),
        ]

    def test_o_valor_pode_continuar_igual(self, logado, contrato):
        resposta = logado.post(url(contrato), renovacao(valor="400.00"))

        assert resposta.status_code == 302
        assert contrato.vigencias.count() == 2


class TestCaCon07DataPosteriorAoInicio:
    @pytest.mark.parametrize("data", ["2026-09-01", "2026-08-31", "2026-01-01"])
    def test_cenario_data_igual_ou_anterior_ao_inicio_da_vigencia_atual(self, logado, contrato, data):
        resposta = logado.post(url(contrato), renovacao(inicio=data))

        assert resposta.status_code == 200
        assert "A data deve ser posterior ao início da vigência atual" in resposta.content.decode()
        assert periodos(contrato) == [(Decimal("400.00"), date(2026, 9, 1), None)]  # nada mudou

    def test_um_dia_depois_ja_vale(self, logado, contrato):
        resposta = logado.post(url(contrato), renovacao(inicio="2026-09-02"))

        assert resposta.status_code == 302
        assert periodos(contrato)[0] == (Decimal("400.00"), date(2026, 9, 1), date(2026, 9, 1))

    def test_a_data_e_comparada_com_a_vigencia_atual_e_nao_com_a_do_contrato(self, logado, contrato):
        logado.post(url(contrato), renovacao("450", "2026-12-01"))

        resposta = logado.post(url(contrato), renovacao("480", "2026-11-15"))  # depois de 01/09, antes de 01/12

        assert "A data deve ser posterior ao início da vigência atual" in resposta.content.decode()
        assert contrato.vigencias.count() == 2


class TestValidacoesEAtomicidade:
    @pytest.mark.parametrize("valor", ["0", "-10", "", "abc"])
    def test_valor_invalido_nao_altera_nada(self, logado, contrato, valor):
        resposta = logado.post(url(contrato), renovacao(valor=valor))

        assert resposta.status_code == 200
        assert periodos(contrato) == [(Decimal("400.00"), date(2026, 9, 1), None)]

    def test_o_valor_zero_mostra_a_mensagem_da_especificacao(self, logado, contrato):
        assert "O valor deve ser maior que zero" in logado.post(url(contrato), renovacao(valor="0")).content.decode()

    def test_se_a_nova_vigencia_falhar_a_anterior_continua_em_aberto(self, contrato):
        """Tudo ou nada: sem a nova vigência, a antiga não pode ter sido fechada."""
        with mock.patch.object(ContratoVigencia.objects, "create", side_effect=RuntimeError("falha")):
            with pytest.raises(RuntimeError):
                servicos.renovar_contrato(contrato, valor=Decimal("450"), data_inicio=date(2026, 12, 1))

        assert periodos(contrato) == [(Decimal("400.00"), date(2026, 9, 1), None)]

    def test_contrato_encerrado_nao_pode_ser_renovado(self, logado, contrato):
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 10, 31), motivo="Mudou de cidade")

        resposta = logado.post(url(contrato), renovacao(), follow=True)

        assert "Só é possível renovar um contrato vigente" in resposta.content.decode()
        assert contrato.vigencias.count() == 1
        with pytest.raises(ValidationError):
            servicos.renovar_contrato(contrato, valor=Decimal("450"), data_inicio=date(2026, 12, 1))

    def test_o_banco_nao_deixa_duas_vigencias_abertas(self, contrato):
        with pytest.raises(IntegrityError), transaction.atomic():
            ContratoVigencia.objects.create(contrato=contrato, valor=100, data_inicio=date(2026, 9, 5))

    def test_exige_login(self, client, contrato):
        resposta = client.get(url(contrato))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))
