"""US-30327 — Criar contrato de aluno (CA-CON-01/02/03)."""
from datetime import date
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from contratos.conftest import criar_aluno, novo_contrato
from contratos.models import Contrato, ContratoVigencia


def url(aluno):
    return reverse("contratos:criar", args=[aluno.pk])


def dados(**alteracoes):
    base = {"modalidade": "MENSALIDADE", "valor": "400.00", "carga_horaria_semanal": "2", "data_inicio": "2026-09-01"}
    base.update(alteracoes)
    return base


class TestCaCon01CriarContrato:
    def test_a_tela_abre_com_as_tres_modalidades(self, logado, aluno):
        resposta = logado.get(url(aluno))

        html = resposta.content.decode()
        assert resposta.status_code == 200
        for rotulo in ("Aula avulsa", "Mensalidade fixa", "Pacote de horas"):
            assert rotulo in html

    def test_cenario_contrato_criado_aparece_na_ficha(self, logado, aluno):
        resposta = logado.post(url(aluno), dados())

        contrato = Contrato.objects.get()
        assert resposta.status_code == 302 and resposta.url == reverse("contratos:detalhe", args=[contrato.pk])
        assert contrato.aluno == aluno and contrato.situacao == "VIGENTE"
        assert contrato.valor_atual == Decimal("400.00")
        ficha = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()
        assert "Mensalidade fixa" in ficha and "R$ 400,00" in ficha and "2 h por semana" in ficha

    @pytest.mark.parametrize("modalidade", ["AVULSA", "MENSALIDADE", "PACOTE"])
    def test_aceita_cada_modalidade(self, logado, aluno, modalidade):
        logado.post(url(aluno), dados(modalidade=modalidade))

        assert Contrato.objects.get().modalidade == modalidade

    def test_a_primeira_vigencia_nasce_com_o_valor_e_o_inicio(self, logado, aluno):
        logado.post(url(aluno), dados(valor="350.50", data_inicio="2026-10-05"))

        vigencia = ContratoVigencia.objects.get()
        assert (vigencia.valor, vigencia.data_inicio, vigencia.data_fim) == (Decimal("350.50"), date(2026, 10, 5), None)

    def test_carga_horaria_fracionada(self, logado, aluno):
        logado.post(url(aluno), dados(carga_horaria_semanal="1.5"))

        assert Contrato.objects.get().carga_horaria_semanal == Decimal("1.5")

    def test_a_ficha_oferece_novo_contrato_quando_nao_ha_vigente(self, logado, aluno):
        ficha = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()

        assert url(aluno) in ficha
        assert "Sem contrato vigente" in ficha


class TestCaCon02UmVigentePorAluno:
    def test_cenario_segundo_contrato_vigente_e_recusado(self, logado, aluno):
        novo_contrato(aluno)

        resposta = logado.post(url(aluno), dados(valor="500"))

        assert resposta.status_code == 200
        # o erro vem da regra de negócio (e não de uma restrição técnica do banco) e aparece uma única vez
        assert list(resposta.context["form"].non_field_errors()) == ["O aluno já possui um contrato vigente."]
        assert resposta.content.decode().count("O aluno já possui um contrato vigente") == 1
        assert Contrato.objects.count() == 1
        assert Contrato.objects.get().valor_atual == Decimal("400.00")

    def test_a_tela_avisa_antes_de_enviar_quando_ja_ha_vigente(self, logado, aluno, contrato):
        html = logado.get(url(aluno)).content.decode()

        assert "O aluno já possui um contrato vigente" in html
        assert reverse("contratos:detalhe", args=[contrato.pk]) in html

    def test_a_ficha_nao_oferece_novo_contrato_quando_ja_ha_vigente(self, logado, aluno, contrato):
        ficha = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()

        assert url(aluno) not in ficha

    def test_depois_de_encerrar_pode_criar_outro(self, logado, aluno, contrato):
        from contratos import servicos
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 10, 31), motivo="Mudou de cidade")

        resposta = logado.post(url(aluno), dados(data_inicio="2026-11-01"))

        assert resposta.status_code == 302
        assert Contrato.objects.filter(aluno=aluno).count() == 2
        assert Contrato.objects.filter(aluno=aluno, situacao="VIGENTE").count() == 1

    def test_contratos_de_alunos_diferentes_nao_se_atrapalham(self, logado, professor, aluno, contrato):
        outro = criar_aluno(professor, nome="Bruno Lima", cpf="11122233344")

        resposta = logado.post(url(outro), dados())

        assert resposta.status_code == 302

    def test_o_banco_tambem_barra_dois_vigentes(self, aluno, contrato):
        """Corrida entre dois cliques: o índice único parcial é a última barreira."""
        with pytest.raises(IntegrityError), transaction.atomic():
            Contrato.objects.create(
                aluno=aluno, modalidade="AVULSA", carga_horaria_semanal=1, data_inicio=date(2026, 9, 2))


class TestCaCon03Valor:
    @pytest.mark.parametrize("valor", ["0", "0.00", "-50", "-0.01"])
    def test_cenario_valor_zero_ou_negativo(self, logado, aluno, valor):
        resposta = logado.post(url(aluno), dados(valor=valor))

        assert resposta.status_code == 200
        assert "O valor deve ser maior que zero" in resposta.content.decode()
        assert not Contrato.objects.exists()

    def test_valor_vazio_ou_texto(self, logado, aluno):
        for valor in ("", "abc"):
            resposta = logado.post(url(aluno), dados(valor=valor))
            assert resposta.status_code == 200
        assert not Contrato.objects.exists()


class TestOutrasValidacoes:
    def test_so_aluno_ativo_recebe_contrato(self, logado, professor):
        inativo = criar_aluno(professor, nome="Inativo", cpf="55566677788", situacao="INATIVO")

        resposta = logado.post(url(inativo), dados())

        assert resposta.status_code == 200
        assert "Só é possível criar contrato para aluno ativo" in resposta.content.decode()
        assert not Contrato.objects.exists()

    def test_a_ficha_de_aluno_inativo_nao_oferece_novo_contrato(self, logado, professor):
        inativo = criar_aluno(professor, nome="Inativo", cpf="55566677788", situacao="INATIVO")

        assert url(inativo) not in logado.get(reverse("alunos:detalhe", args=[inativo.pk])).content.decode()

    @pytest.mark.parametrize("carga", ["0", "-2", "169", "", "abc"])
    def test_carga_horaria_invalida(self, logado, aluno, carga):
        resposta = logado.post(url(aluno), dados(carga_horaria_semanal=carga))

        assert resposta.status_code == 200
        assert not Contrato.objects.exists()

    @pytest.mark.parametrize("data", ["", "2026-13-45", "32/01/2026", "ontem"])
    def test_data_de_inicio_invalida(self, logado, aluno, data):
        resposta = logado.post(url(aluno), dados(data_inicio=data))

        assert resposta.status_code == 200
        assert not Contrato.objects.exists()

    def test_a_data_no_formato_brasileiro_tambem_e_aceita(self, logado, aluno):
        logado.post(url(aluno), dados(data_inicio="01/09/2026"))

        assert Contrato.objects.get().data_inicio == date(2026, 9, 1)

    def test_aluno_de_outro_professor_da_404(self, logado, aluno_do_outro):
        assert logado.get(url(aluno_do_outro)).status_code == 404
        assert logado.post(url(aluno_do_outro), dados()).status_code == 404
        assert not Contrato.objects.exists()

    def test_exige_login(self, client, aluno):
        resposta = client.get(url(aluno))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))
