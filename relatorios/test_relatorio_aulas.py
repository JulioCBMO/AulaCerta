"""US-30353 — Relatório de aulas realizadas (CA-RAUL-01, CA-RAUL-02)."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from agenda.apoio_s3 import aluno_do_outro, criar_aluno, local, nova_aula  # noqa: F401
from agenda.models import Aula
from relatorios import servicos
from relatorios.apoio import linhas_csv

PERIODO = {"de": "2026-11-01", "ate": "2026-11-30"}


def url():
    return reverse("relatorios:aulas")


def realizada(professor, aluno, dia, hora=10, duracao=60, minuto=0, status=Aula.Status.REALIZADA):
    return nova_aula(professor, aluno, local(dia, hora, minuto), duracao=duracao, status=status)


@pytest.fixture
def novembro(professor):
    """Maria: 8 aulas de 1 h; Bruno: 4 aulas de 1h30."""
    maria = criar_aluno(professor)
    bruno = criar_aluno(professor, nome="Bruno", cpf="22222222222")
    for dia in range(2, 10):
        realizada(professor, maria, date(2026, 11, dia))
    for dia in (3, 10, 17, 24):
        realizada(professor, bruno, date(2026, 11, dia), hora=14, duracao=90)
    return maria, bruno


class TestCaRaul01HorasPorAluno:
    def test_cenario_horas_por_aluno_no_mes(self, logado, novembro):
        resposta = logado.get(url(), PERIODO)

        assert [(l["nome"], l["aulas"], l["horas"]) for l in resposta.context["linhas"]] == [
            ("Bruno", 4, Decimal("6.00")), ("Maria Silva", 8, Decimal("8.00")),
        ]
        assert resposta.context["totais"]["aulas"] == 12
        assert resposta.context["totais"]["horas"] == Decimal("14.00")

    def test_a_tela_mostra_aulas_horas_e_o_total(self, logado, novembro):
        html = logado.get(url(), PERIODO).content.decode()

        assert ">12</th>" in html and ">14h</th>" in html
        assert "8h" in html and "6h" in html

    def test_so_conta_aulas_realizadas(self, logado, professor, novembro):
        maria, _ = novembro
        realizada(professor, maria, date(2026, 11, 20), status=Aula.Status.FALTA)
        realizada(professor, maria, date(2026, 11, 21), status=Aula.Status.CANCELADA)
        realizada(professor, maria, date(2026, 11, 22), status=Aula.Status.AGENDADA)

        assert logado.get(url(), PERIODO).context["totais"]["aulas"] == 12

    def test_nao_mostra_aluno_sem_aula_no_periodo(self, logado, professor, novembro):
        criar_aluno(professor, nome="Sem aula", cpf="33333333333")

        nomes = [l["nome"] for l in logado.get(url(), PERIODO).context["linhas"]]

        assert "Sem aula" not in nomes

    def test_isolamento_entre_professores(self, logado, novembro, outro_professor, aluno_do_outro):
        realizada(outro_professor, aluno_do_outro, date(2026, 11, 5), duracao=600)

        assert logado.get(url(), PERIODO).context["totais"]["aulas"] == 12

    def test_sem_aulas(self, logado, db):
        resposta = logado.get(url(), PERIODO)

        assert resposta.context["linhas"] == [] and resposta.context["totais"]["aulas"] == 0
        assert "Nenhuma aula realizada no período" in resposta.content.decode()


class TestPeriodo:
    def test_bordas_inclusivas_no_fuso_local(self, professor):
        maria = criar_aluno(professor)
        realizada(professor, maria, date(2026, 11, 1), hora=0)                 # 01/11 00:00 — dentro
        realizada(professor, maria, date(2026, 11, 30), hora=23, minuto=30)    # 30/11 23:30 — dentro
        realizada(professor, maria, date(2026, 12, 1), hora=0)                 # 01/12 00:00 — fora
        realizada(professor, maria, date(2026, 10, 31), hora=23, minuto=59)    # 31/10 23:59 — fora

        _, totais = servicos.relatorio_aulas(professor, date(2026, 11, 1), date(2026, 11, 30))

        assert totais["aulas"] == 2

    def test_um_unico_dia(self, professor):
        maria = criar_aluno(professor)
        realizada(professor, maria, date(2026, 11, 5))

        _, totais = servicos.relatorio_aulas(professor, date(2026, 11, 5), date(2026, 11, 5))

        assert totais["aulas"] == 1

    def test_sem_filtro_usa_o_mes_atual(self, logado, professor):
        maria = criar_aluno(professor)
        hoje = timezone.localdate()
        realizada(professor, maria, hoje, hora=12)
        realizada(professor, maria, hoje.replace(day=1) - timedelta(days=1), hora=12)  # mês anterior: fora

        resposta = logado.get(url())

        assert resposta.context["totais"]["aulas"] == 1
        assert resposta.context["de"] == hoje.replace(day=1)

    def test_periodo_invertido_mostra_o_erro_e_usa_o_padrao(self, logado, novembro):
        resposta = logado.get(url(), {"de": "2026-11-30", "ate": "2026-11-01"})

        assert "A data final não pode ser anterior à data inicial." in resposta.context["form"].errors["ate"]
        assert resposta.status_code == 200

    def test_data_invalida(self, logado, db):
        resposta = logado.get(url(), {"de": "31/02/2026"})

        assert "de" in resposta.context["form"].errors


class TestHoras:
    @pytest.mark.parametrize("minutos, texto", [(0, "0h"), (60, "1h"), (90, "1h30"), (45, "0h45"), (125, "2h05"), (None, "0h")])
    def test_formatar_horas(self, minutos, texto):
        assert servicos.formatar_horas(minutos) == texto

    def test_horas_decimais_arredondam_em_centesimos(self, professor):
        maria = criar_aluno(professor)
        realizada(professor, maria, date(2026, 11, 5), duracao=50)

        linhas, totais = servicos.relatorio_aulas(professor, date(2026, 11, 1), date(2026, 11, 30))

        assert linhas[0]["horas"] == Decimal("0.83") and totais["horas"] == Decimal("0.83")


class TestCsv:
    def test_csv_com_linha_de_total(self, logado, novembro):
        resposta = logado.get(url(), {**PERIODO, "formato": "csv"})

        assert linhas_csv(resposta) == [
            ["Aluno", "Aulas realizadas", "Horas"], ["Bruno", "4", "6,00"], ["Maria Silva", "8", "8,00"], ["Total", "12", "14,00"],
        ]
        assert "relatorio-aulas-20261101-20261130.csv" in resposta["Content-Disposition"]

    def test_o_link_leva_o_periodo(self, logado, novembro):
        link = logado.get(url(), PERIODO).context["csv_url"]

        assert "de=2026-11-01" in link and "ate=2026-11-30" in link and "formato=csv" in link

    def test_exige_login(self, client, db):
        assert client.get(url()).status_code == 302
