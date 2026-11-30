"""
Casos de teste funcionais da Sprint 03 — Épicos D (financeiro) e E (relatórios).

Como os da Sprint 02, percorrem o sistema pelas telas, com login real. A numeração
(CT51 em diante) segue a da especificação funcional; os casos dos Épicos A, B e C
(conta, contratos e agenda) entram nesta mesma sequência quando forem numerados.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from agenda.models import Aula
from financeiro.models import Mensalidade, Pagamento

from .apoio import (  # noqa: F401 (fixtures)
    criar_aluno,
    hasher_rapido,
    navegador,
    outro_professor,
    professor,
)


def contrato(navegador, aluno, valor="400.00"):
    navegador.post(f"/contratos/novo/{aluno.pk}/", {
        "modalidade": "MENSALIDADE", "valor": valor, "carga_horaria_semanal": "2",
        "data_inicio": (timezone.localdate() - timedelta(days=60)).isoformat(),
    })


def mensalidade_nova(navegador, aluno, competencia, valor="400.00", vencimento=None):
    return navegador.post(f"/financeiro/mensalidades/nova/{aluno.pk}/", {
        "competencia": competencia.isoformat(), "valor_total": valor,
        "data_vencimento": (vencimento or competencia.replace(day=10)).isoformat(), "observacoes": "",
    })


class TestFinanceiro:
    def test_ct51_lancar_mensalidade_com_valor_e_vencimento_sugeridos(self, navegador, professor):
        maria = criar_aluno(professor)
        contrato(navegador, maria, valor="400.00")
        hoje = timezone.localdate()

        html = navegador.get(f"/financeiro/mensalidades/nova/{maria.pk}/").content.decode()
        assert 'value="400.00"' in html and f'value="{hoje.replace(day=10).isoformat()}"' in html

        resposta = mensalidade_nova(navegador, maria, hoje.replace(day=1), vencimento=hoje + timedelta(days=5))
        assert resposta.status_code == 302
        m = Mensalidade.objects.get(aluno=maria)
        assert m.status == Mensalidade.Status.PENDENTE and m.competencia == hoje.replace(day=1)

    def test_ct52_competencia_repetida_e_recusada(self, navegador, professor):
        maria = criar_aluno(professor)
        competencia = timezone.localdate().replace(day=1)
        mensalidade_nova(navegador, maria, competencia)

        resposta = mensalidade_nova(navegador, maria, competencia)

        assert "Já existe mensalidade deste aluno nesta competência" in resposta.content.decode()
        assert Mensalidade.objects.filter(aluno=maria).count() == 1

    def test_ct53_mensalidade_vencida_aparece_como_vencida_na_lista(self, navegador, professor):
        maria = criar_aluno(professor)
        passado = (timezone.localdate() - timedelta(days=40)).replace(day=1)
        mensalidade_nova(navegador, maria, passado, vencimento=passado.replace(day=10))

        html = navegador.get("/financeiro/mensalidades/").content.decode()

        assert "Vencida" in html
        assert Mensalidade.objects.get(aluno=maria).status == Mensalidade.Status.VENCIDO

    def test_ct54_ajustar_valor_e_bloquear_mensalidade_paga(self, navegador, professor):
        maria = criar_aluno(professor)
        competencia = timezone.localdate().replace(day=1)
        mensalidade_nova(navegador, maria, competencia, vencimento=timezone.localdate() + timedelta(days=5))
        m = Mensalidade.objects.get(aluno=maria)

        resposta = navegador.post(f"/financeiro/mensalidades/{m.pk}/editar/", {
            "valor_total": "350.00", "data_vencimento": (timezone.localdate() + timedelta(days=7)).isoformat(),
        }, follow=True)
        assert "Mensalidade atualizada" in resposta.content.decode()

        navegador.post(f"/financeiro/mensalidades/{m.pk}/pagar/", {"valor_pago": "350.00", "forma_pagamento": "PIX"})
        bloqueada = navegador.get(f"/financeiro/mensalidades/{m.pk}/editar/", follow=True)
        assert "Mensalidades pagas não podem ser alteradas" in bloqueada.content.decode()

    def test_ct55_historico_e_situacao_financeira_do_aluno(self, navegador, professor):
        maria = criar_aluno(professor)
        passado = (timezone.localdate() - timedelta(days=40)).replace(day=1)
        mensalidade_nova(navegador, maria, passado, valor="300.00", vencimento=passado.replace(day=10))
        m = Mensalidade.objects.get(aluno=maria)
        navegador.post(f"/financeiro/mensalidades/{m.pk}/pagar/", {"valor_pago": "100.00", "forma_pagamento": "PIX"})

        ficha = navegador.get(f"/alunos/{maria.pk}/").content.decode()
        historico = navegador.get(f"/financeiro/aluno/{maria.pk}/historico/").context

        assert "Inadimplente" in ficha and "R$ 200,00" in ficha
        assert [e["tipo"] for e in historico["eventos"]] == ["Mensalidade", "Pagamento"]
        assert historico["saldo_final"] == Decimal("200.00")

    def test_ct56_pagamentos_do_mes_com_total(self, navegador, professor):
        maria = criar_aluno(professor)
        m = Mensalidade.objects.create(
            aluno=maria, competencia=date(2026, 11, 1), valor_total=Decimal("950.00"), data_vencimento=date(2026, 11, 10),
        )
        for dia, valor in ((3, "400.00"), (15, "350.00"), (30, "200.00")):
            Pagamento.objects.create(mensalidade=m, valor_pago=Decimal(valor), data_pagamento=date(2026, 11, dia), forma_pagamento="PIX")

        resposta = navegador.get("/financeiro/pagamentos/", {"de": "2026-11-01", "ate": "2026-11-30"})

        assert len(list(resposta.context["pagamentos"])) == 3 and "R$ 950,00" in resposta.content.decode()

    def test_ct57_pendencias_com_total_e_filtro_de_vencidas(self, navegador, professor):
        maria = criar_aluno(professor)
        hoje = timezone.localdate()
        for deslocamento, valor, venc in ((0, "400.00", 5), (-1, "400.00", -10)):
            indice = hoje.year * 12 + hoje.month - 1 + deslocamento
            mensalidade_nova(navegador, maria, date(indice // 12, indice % 12 + 1, 1), valor=valor,
                             vencimento=hoje + timedelta(days=venc))

        todas = navegador.get("/financeiro/pendencias/")
        so_vencidas = navegador.get("/financeiro/pendencias/", {"situacao": "VENCIDO"})

        assert "R$ 800,00" in todas.content.decode()
        assert len(so_vencidas.context["itens"]) == 1


class TestRelatorios:
    def test_ct58_relatorio_de_aulas_com_horas_por_aluno(self, navegador, professor):
        maria = criar_aluno(professor)
        bruno = criar_aluno(professor, nome="Bruno", cpf="22222222222")
        for dia in range(2, 10):
            Aula.objects.create(professor=professor, aluno=maria, status=Aula.Status.REALIZADA, duracao_minutos=60,
                                data_hora_inicio=timezone.make_aware(datetime(2026, 11, dia, 10)))
        for dia in (3, 10, 17, 24):
            Aula.objects.create(professor=professor, aluno=bruno, status=Aula.Status.REALIZADA, duracao_minutos=90,
                                data_hora_inicio=timezone.make_aware(datetime(2026, 11, dia, 14)))

        resposta = navegador.get("/relatorios/aulas/", {"de": "2026-11-01", "ate": "2026-11-30"})

        assert resposta.context["totais"]["aulas"] == 12
        assert resposta.context["totais"]["horas"] == Decimal("14.00")

    def test_ct59_relatorio_de_alunos_e_exportacao_csv(self, navegador, professor):
        for i in range(5):
            criar_aluno(professor, nome=f"Ativo {i}", cpf=f"1000000000{i}")
        for i in range(2):
            criar_aluno(professor, nome=f"Inativo {i}", cpf=f"2000000000{i}", situacao="INATIVO")

        tela = navegador.get("/relatorios/alunos/", {"situacao": "ATIVO"})
        csv = navegador.get("/relatorios/alunos/", {"situacao": "ATIVO", "formato": "csv"})

        assert len(tela.context["linhas"]) == 5
        assert csv.content.decode("utf-8-sig").count("\r\n") == 6  # cabeçalho + 5 alunos

    def test_ct60_relatorio_financeiro_bate_com_o_painel(self, navegador, professor):
        maria = criar_aluno(professor)
        hoje = timezone.localdate()
        mensalidade_nova(navegador, maria, hoje.replace(day=1), valor="400.00", vencimento=hoje + timedelta(days=5))
        m = Mensalidade.objects.get(aluno=maria)
        navegador.post(f"/financeiro/mensalidades/{m.pk}/pagar/", {"valor_pago": "150.00", "forma_pagamento": "PIX"})

        painel = navegador.get("/").context
        mes = f"{hoje:%Y-%m}"
        linha = navegador.get("/relatorios/financeiro/", {"de": mes, "ate": mes}).context["linhas"][0]

        assert linha["faturado"] == painel["faturamento_gerado"] == Decimal("400.00")
        assert linha["em_aberto"] == painel["valor_pendente"] == Decimal("250.00")
