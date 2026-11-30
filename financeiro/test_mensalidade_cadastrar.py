"""US-30346 — Cadastrar mensalidade do aluno (CA-MEN-01, CA-MEN-02, CA-MEN-04)."""
from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from accounts.models import Professor
from agenda.apoio_s3 import aluno, aluno_do_outro, com_contrato, criar_aluno  # noqa: F401
from financeiro import servicos
from financeiro.apoio_s3 import dias, mensalidade
from financeiro.models import Mensalidade


def url(aluno):
    return reverse("financeiro:nova_do_aluno", args=[aluno.pk])


def dados(competencia="2026-11-01", valor="400.00", vencimento="2026-11-10", observacoes=""):
    return {"competencia": competencia, "valor_total": valor, "data_vencimento": vencimento,
            "observacoes": observacoes}


class TestCaMen01Sugestoes:
    def test_o_formulario_sugere_o_valor_do_contrato_e_o_vencimento_das_preferencias(self, logado, aluno):
        com_contrato(aluno, valor="400.00")

        resposta = logado.get(url(aluno), {"competencia": "2026-11"})

        form = resposta.context["form"]
        assert form.fields["valor_total"].initial == Decimal("400.00")
        assert form.fields["data_vencimento"].initial == date(2026, 11, 10)  # dia 10 é o padrão
        html = resposta.content.decode()
        assert 'value="400.00"' in html and 'value="2026-11-10"' in html and 'value="2026-11-01"' in html

    def test_o_vencimento_acompanha_o_dia_alterado_nas_preferencias(self, logado, professor, aluno):
        preferencias = Professor.do_usuario(professor)
        preferencias.dia_vencimento_padrao = 5
        preferencias.save()

        form = logado.get(url(aluno), {"competencia": "2026-11"}).context["form"]

        assert form.fields["data_vencimento"].initial == date(2026, 11, 5)

    def test_sem_contrato_vigente_nao_sugere_valor(self, logado, aluno):
        resposta = logado.get(url(aluno))

        assert resposta.context["form"].fields["valor_total"].initial is None
        assert "não tem contrato vigente" in resposta.content.decode()

    def test_usa_o_valor_atual_depois_de_uma_renovacao(self, logado, aluno):
        from contratos import servicos as contratos_servicos

        contrato = com_contrato(aluno, valor="400.00", inicio=date(2026, 1, 1))
        contratos_servicos.renovar_contrato(contrato, valor=Decimal("450.00"), data_inicio=date(2026, 6, 1))

        form = logado.get(url(aluno)).context["form"]

        assert form.fields["valor_total"].initial == Decimal("450.00")

    @pytest.mark.parametrize("valor", ["abc", "2026-13", "", None])
    def test_competencia_invalida_na_url_cai_no_mes_atual(self, logado, aluno, valor):
        parametros = {} if valor is None else {"competencia": valor}

        resposta = logado.get(url(aluno), parametros)

        assert resposta.status_code == 200
        assert resposta.context["form"].fields["competencia"].initial.day == 1


class TestSalvarMensalidade:
    def test_cenario_lancar_mensalidade_de_novembro(self, logado, aluno):
        com_contrato(aluno)

        resposta = logado.post(url(aluno), dados())

        assert resposta.status_code == 302
        assert resposta.url == reverse("financeiro:mensalidades")
        m = Mensalidade.objects.get(aluno=aluno)
        assert (m.competencia, m.valor_total, m.data_vencimento) == (date(2026, 11, 1), Decimal("400.00"), date(2026, 11, 10))
        assert m.status == Mensalidade.Status.PENDENTE

    def test_a_competencia_e_normalizada_para_o_dia_1(self, logado, aluno):
        logado.post(url(aluno), dados(competencia="2026-11-17"))

        assert Mensalidade.objects.get(aluno=aluno).competencia == date(2026, 11, 1)

    def test_o_saldo_devedor_do_aluno_soma_cada_mensalidade_lancada(self, logado, aluno):
        logado.post(url(aluno), dados(competencia="2026-11-01"))
        aluno.refresh_from_db()
        assert aluno.saldo_devedor == Decimal("400.00")

        logado.post(url(aluno), dados(competencia="2026-12-01", valor="150.50", vencimento="2026-12-10"))
        aluno.refresh_from_db()
        assert aluno.saldo_devedor == Decimal("550.50")

    def test_mostra_a_mensagem_de_sucesso(self, logado, aluno):
        resposta = logado.post(url(aluno), dados(), follow=True)

        assert "Mensalidade lançada." in resposta.content.decode()

    def test_observacoes_sao_guardadas_sem_espacos_nas_pontas(self, logado, aluno):
        logado.post(url(aluno), dados(observacoes="  desconto de irmão  "))

        assert Mensalidade.objects.get(aluno=aluno).observacoes == "desconto de irmão"

    def test_aluno_de_outro_professor_da_404(self, logado, aluno_do_outro):
        assert logado.get(url(aluno_do_outro)).status_code == 404
        assert logado.post(url(aluno_do_outro), dados()).status_code == 404
        assert not Mensalidade.objects.exists()

    def test_exige_login(self, client, aluno):
        resposta = client.get(url(aluno))

        assert resposta.status_code == 302 and "/login/" in resposta.url

    def test_a_tela_de_escolha_lista_so_os_alunos_do_professor(self, logado, aluno, aluno_do_outro):
        resposta = logado.get(reverse("financeiro:nova"))

        assert [a.nome for a in resposta.context["alunos"]] == ["Maria Silva"]
        assert url(aluno) in resposta.content.decode()


class TestCaMen02CompetenciaRepetida:
    def test_cenario_segunda_mensalidade_do_mesmo_mes_e_recusada(self, logado, aluno):
        logado.post(url(aluno), dados())

        resposta = logado.post(url(aluno), dados(valor="500.00"))

        assert resposta.status_code == 200
        assert servicos.MSG_DUPLICADA in resposta.context["form"].non_field_errors()
        assert "Já existe mensalidade deste aluno nesta competência" in resposta.content.decode()
        assert Mensalidade.objects.filter(aluno=aluno).count() == 1

    def test_qualquer_dia_do_mesmo_mes_conta_como_a_mesma_competencia(self, logado, aluno):
        logado.post(url(aluno), dados(competencia="2026-11-01"))

        resposta = logado.post(url(aluno), dados(competencia="2026-11-25"))

        assert servicos.MSG_DUPLICADA in resposta.context["form"].non_field_errors()

    def test_a_duplicada_nao_mexe_no_saldo_devedor(self, logado, aluno):
        logado.post(url(aluno), dados())
        logado.post(url(aluno), dados())

        aluno.refresh_from_db()
        assert aluno.saldo_devedor == Decimal("400.00")

    def test_outro_mes_e_outro_aluno_podem(self, logado, professor, aluno):
        outra = criar_aluno(professor, nome="Bruno", cpf="22222222222")

        logado.post(url(aluno), dados(competencia="2026-11-01"))
        logado.post(url(aluno), dados(competencia="2026-12-01", vencimento="2026-12-10"))
        logado.post(url(outra), dados(competencia="2026-11-01"))

        assert Mensalidade.objects.count() == 3

    def test_mensalidade_de_outro_professor_nao_conta_como_duplicada(self, logado, aluno, aluno_do_outro):
        mensalidade(aluno_do_outro, competencia=date(2026, 11, 1))

        resposta = logado.post(url(aluno), dados())

        assert resposta.status_code == 302


class TestValidacoes:
    @pytest.mark.parametrize("valor", ["0", "0.00", "-5"])
    def test_valor_precisa_ser_maior_que_zero(self, logado, aluno, valor):
        resposta = logado.post(url(aluno), dados(valor=valor))

        assert resposta.status_code == 200
        assert servicos.MSG_VALOR in resposta.context["form"].errors["valor_total"]
        assert not Mensalidade.objects.exists()

    @pytest.mark.parametrize("campo", ["competencia", "valor_total", "data_vencimento"])
    def test_campos_obrigatorios(self, logado, aluno, campo):
        corpo = dados()
        corpo[campo] = ""

        resposta = logado.post(url(aluno), corpo)

        assert resposta.status_code == 200 and campo in resposta.context["form"].errors
        assert not Mensalidade.objects.exists()

    def test_o_servico_tambem_recusa_valor_invalido(self, aluno):
        with pytest.raises(ValidationError) as erro:
            servicos.criar_mensalidade(
                aluno=aluno, competencia=date(2026, 11, 1), valor_total=Decimal("0"),
                data_vencimento=date(2026, 11, 10),
            )

        assert servicos.MSG_VALOR in erro.value.message_dict["valor_total"]
        assert not Mensalidade.objects.exists()


class TestCaMen04MarcacaoDeVencidas:
    def test_pendente_com_vencimento_no_passado_vira_vencida(self, professor, aluno):
        m = mensalidade(aluno, vencimento=dias(-1))

        assert servicos.marcar_vencidas(professor) == 1

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.VENCIDO

    def test_vencer_hoje_ainda_nao_e_atraso(self, professor, aluno):
        m = mensalidade(aluno, vencimento=dias(0))

        assert servicos.marcar_vencidas(professor) == 0

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.PENDENTE

    def test_paga_nao_muda(self, professor, aluno):
        m = mensalidade(aluno, vencimento=dias(-30), status=Mensalidade.Status.PAGO)

        servicos.marcar_vencidas(professor)

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.PAGO

    def test_so_as_mensalidades_do_professor(self, professor, aluno, aluno_do_outro):
        alheia = mensalidade(aluno_do_outro, vencimento=dias(-10))

        servicos.marcar_vencidas(professor)

        alheia.refresh_from_db()
        assert alheia.status == Mensalidade.Status.PENDENTE

    def test_cenario_a_lista_mostra_a_mensalidade_vencida(self, logado, aluno):
        m = mensalidade(aluno, vencimento=dias(-20))

        resposta = logado.get(reverse("financeiro:mensalidades"))

        assert "Vencida" in resposta.content.decode()
        m.refresh_from_db()
        assert m.status == Mensalidade.Status.VENCIDO

    def test_a_ficha_do_aluno_tambem_marca(self, logado, aluno):
        m = mensalidade(aluno, vencimento=dias(-20))

        logado.get(reverse("alunos:detalhe", args=[aluno.pk]))

        m.refresh_from_db()
        assert m.status == Mensalidade.Status.VENCIDO

    def test_o_comando_marca_de_todos_os_professores(self, aluno, aluno_do_outro):
        a = mensalidade(aluno, vencimento=dias(-3))
        b = mensalidade(aluno_do_outro, vencimento=dias(-3))
        saida = StringIO()

        call_command("marcar_vencidas", stdout=saida)

        a.refresh_from_db()
        b.refresh_from_db()
        assert a.status == b.status == Mensalidade.Status.VENCIDO
        assert "2 mensalidade(s)" in saida.getvalue()
