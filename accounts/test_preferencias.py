"""
US-30319 — Visualizar preferências do professor (CA-PREF-01/02).
US-30320 — Alterar preferências do professor (CA-PREF-03/04).
"""
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.urls import reverse

from accounts.models import Professor

VER = reverse("accounts:preferencias")
EDITAR = reverse("accounts:preferencias_editar")


def dados(**alteracoes):
    base = {"valor_hora_padrao": "", "antecedencia_minima_cancelamento_horas": "24", "dia_vencimento_padrao": "10"}
    base.update(alteracoes)
    return base


class TestCaPref01ValoresIniciais:
    def test_cenario_conta_nova_mostra_24h_dia_10_e_valor_nao_informado(self, client, db):
        User.objects.create_user(username="nova", password="SenhaForte#2026")
        client.login(username="nova", password="SenhaForte#2026")

        html = client.get(VER).content.decode()

        assert "24 horas" in html
        assert "Dia 10" in html
        assert "Não informado" in html

    def test_o_valor_inicial_e_nulo_e_nao_zero(self, professor):
        assert Professor.objects.get(user=professor).valor_hora_padrao is None

    def test_com_valor_definido_mostra_em_reais(self, logado, professor):
        Professor.objects.filter(user=professor).update(valor_hora_padrao=Decimal("80.00"))

        html = logado.get(VER).content.decode()

        assert "R$ 80,00" in html
        assert "Não informado" not in html

    def test_a_tela_oferece_o_botao_de_editar(self, logado):
        assert EDITAR in logado.get(VER).content.decode()

    def test_cada_professor_ve_as_proprias_preferencias(self, client, professor, outro_professor):
        Professor.objects.filter(user=outro_professor).update(dia_vencimento_padrao=25)
        client.force_login(professor)

        html = client.get(VER).content.decode()

        assert "Dia 10" in html
        assert "Dia 25" not in html

    def test_exige_login(self, client, db):
        for url in (VER, EDITAR):
            resposta = client.get(url)
            assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))


class TestCaPref03AlterarPreferencias:
    def test_a_tela_de_edicao_vem_preenchida(self, logado):
        html = logado.get(EDITAR).content.decode()

        assert 'value="24"' in html
        assert 'value="10"' in html

    def test_cenario_alterar_valor_antecedencia_e_vencimento(self, logado, professor):
        resposta = logado.post(EDITAR, dados(
            valor_hora_padrao="80.00", antecedencia_minima_cancelamento_horas="12", dia_vencimento_padrao="5"))

        assert resposta.status_code == 302 and resposta.url == VER
        preferencias = Professor.objects.get(user=professor)
        assert preferencias.valor_hora_padrao == Decimal("80.00")
        assert preferencias.antecedencia_minima_cancelamento_horas == 12
        assert preferencias.dia_vencimento_padrao == 5
        html = logado.get(VER).content.decode()
        assert "Preferências atualizadas" in html
        assert "R$ 80,00" in html and "12 horas" in html and "Dia 5" in html

    def test_o_valor_hora_pode_voltar_a_nao_informado(self, logado, professor):
        Professor.objects.filter(user=professor).update(valor_hora_padrao=Decimal("80.00"))

        logado.post(EDITAR, dados(valor_hora_padrao=""))

        assert Professor.objects.get(user=professor).valor_hora_padrao is None

    @pytest.mark.parametrize("dia", ["1", "28"])
    def test_os_limites_do_dia_de_vencimento_sao_aceitos(self, logado, professor, dia):
        resposta = logado.post(EDITAR, dados(dia_vencimento_padrao=dia))

        assert resposta.status_code == 302

    def test_antecedencia_zero_significa_sem_prazo_e_e_aceita(self, logado, professor):
        resposta = logado.post(EDITAR, dados(antecedencia_minima_cancelamento_horas="0"))

        assert resposta.status_code == 302

    def test_so_altera_as_preferencias_do_proprio_professor(self, client, professor, outro_professor):
        client.force_login(professor)

        client.post(EDITAR, dados(dia_vencimento_padrao="3"))

        assert Professor.objects.get(user=outro_professor).dia_vencimento_padrao == 10


class TestCaPref04Validacoes:
    @pytest.mark.parametrize("dia", ["31", "29", "0", "-1", "100"])
    def test_cenario_dia_de_vencimento_fora_de_1_a_28(self, logado, professor, dia):
        resposta = logado.post(EDITAR, dados(dia_vencimento_padrao=dia))

        assert resposta.status_code == 200
        assert "O dia de vencimento deve estar entre 1 e 28" in resposta.content.decode()
        assert Professor.objects.get(user=professor).dia_vencimento_padrao == 10  # nada foi salvo

    def test_dia_de_vencimento_vazio_ou_texto(self, logado):
        for valor in ("", "abc"):
            resposta = logado.post(EDITAR, dados(dia_vencimento_padrao=valor))
            assert resposta.status_code == 200
            assert "entre 1 e 28" in resposta.content.decode()

    @pytest.mark.parametrize("valor", ["0", "-10", "0.00"])
    def test_valor_hora_deve_ser_maior_que_zero(self, logado, professor, valor):
        resposta = logado.post(EDITAR, dados(valor_hora_padrao=valor))

        assert resposta.status_code == 200
        assert "O valor-hora deve ser maior que zero" in resposta.content.decode()
        assert Professor.objects.get(user=professor).valor_hora_padrao is None

    def test_antecedencia_negativa_ou_exagerada_e_recusada(self, logado, professor):
        for valor in ("-1", "721"):
            resposta = logado.post(EDITAR, dados(antecedencia_minima_cancelamento_horas=valor))
            assert resposta.status_code == 200, valor
            assert "entre 0 e 720 horas" in resposta.content.decode(), valor
        assert Professor.objects.get(user=professor).antecedencia_minima_cancelamento_horas == 24

    def test_erros_nao_apagam_o_que_ja_estava_salvo(self, logado, professor):
        Professor.objects.filter(user=professor).update(valor_hora_padrao=Decimal("50.00"))

        logado.post(EDITAR, dados(valor_hora_padrao="90", dia_vencimento_padrao="31"))

        assert Professor.objects.get(user=professor).valor_hora_padrao == Decimal("50.00")


class TestConstraintsDoBanco:
    """O banco recusa o que a tela já recusou (defesa em profundidade)."""

    def test_dia_de_vencimento_fora_do_intervalo(self, professor):
        with pytest.raises(IntegrityError), transaction.atomic():
            Professor.objects.filter(user=professor).update(dia_vencimento_padrao=31)

    def test_valor_hora_zero(self, professor):
        with pytest.raises(IntegrityError), transaction.atomic():
            Professor.objects.filter(user=professor).update(valor_hora_padrao=Decimal("0"))

    def test_valor_hora_nulo_e_permitido(self, professor):
        Professor.objects.filter(user=professor).update(valor_hora_padrao=None)
