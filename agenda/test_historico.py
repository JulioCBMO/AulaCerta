"""US-30342 / US-30343 — Histórico de aulas do aluno e filtros."""
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.urls import reverse

from agenda.apoio_s3 import aluno, aluno_do_outro, criar_aluno, local, nova_aula  # noqa: F401
from agenda.models import Aula

LONGO = "Revisão de frações e problemas de porcentagem do dia a dia, com exercícios práticos."


def url(aluno):
    return reverse("agenda:historico", args=[aluno.pk])


def realizada(professor, aluno, dia, hora=10, **extra):
    return nova_aula(professor, aluno, local(dia, hora), status="REALIZADA", conteudo_trabalhado=LONGO, **extra)


@pytest.fixture
def quinze(professor, aluno):
    base = date(2026, 6, 1)
    return [realizada(professor, aluno, base + timedelta(days=i)) for i in range(15)]


def ids(resposta):
    return [a.pk for a in resposta.context["pagina"]]


class TestCaHis01Historico:
    def test_cenario_15_aulas_10_na_primeira_pagina_e_5_na_segunda(self, logado, aluno, quinze):
        primeira = logado.get(url(aluno))
        segunda = logado.get(url(aluno), {"page": 2})

        assert primeira.status_code == 200
        assert (len(ids(primeira)), len(ids(segunda))) == (10, 5)
        assert primeira.context["total"] == 15
        assert "15 aulas" in primeira.content.decode()

    def test_da_mais_recente_para_a_mais_antiga(self, logado, aluno, quinze):
        todas = ids(logado.get(url(aluno))) + ids(logado.get(url(aluno), {"page": 2}))

        assert todas == [a.pk for a in sorted(quinze, key=lambda a: a.data_hora_inicio, reverse=True)]

    def test_so_mostra_aulas_com_desfecho_e_nunca_as_agendadas(self, logado, professor, aluno):
        nova_aula(professor, aluno, local(date(2026, 6, 1)), status="AGENDADA")
        realizada(professor, aluno, date(2026, 6, 2))
        nova_aula(professor, aluno, local(date(2026, 6, 3)), status="FALTA", tipo_falta="JUSTIFICADA")
        nova_aula(professor, aluno, local(date(2026, 6, 4)), status="CANCELADA", motivo_cancelamento="Viagem")

        resposta = logado.get(url(aluno))

        assert {a.status for a in resposta.context["pagina"]} == {"REALIZADA", "FALTA", "CANCELADA"}

    def test_so_as_aulas_do_proprio_aluno(self, logado, professor, aluno):
        outro = criar_aluno(professor, nome="Bruno", cpf="11122233344")
        minha = realizada(professor, aluno, date(2026, 6, 1))
        realizada(professor, outro, date(2026, 6, 2))

        assert ids(logado.get(url(aluno))) == [minha.pk]

    def test_aluno_de_outro_professor_da_404(self, logado, outro_professor, aluno_do_outro):
        realizada(outro_professor, aluno_do_outro, date(2026, 6, 1))

        assert logado.get(url(aluno_do_outro)).status_code == 404

    def test_a_ficha_leva_ao_historico_completo(self, logado, aluno):
        ficha = logado.get(reverse("alunos:detalhe", args=[aluno.pk])).content.decode()

        assert url(aluno) in ficha and "Ver histórico completo" in ficha

    def test_resume_o_que_aconteceu_em_cada_aula(self, logado, professor, aluno):
        realizada(professor, aluno, date(2026, 6, 1))
        nova_aula(professor, aluno, local(date(2026, 6, 2)), status="CANCELADA", motivo_cancelamento="Viagem")
        nova_aula(professor, aluno, local(date(2026, 6, 3)), status="FALTA", tipo_falta="NAO_JUSTIFICADA",
                  observacoes="Não avisou")

        html = logado.get(url(aluno)).content.decode()

        assert "Revisão de frações" in html and "Viagem" in html and "Não avisou" in html

    def test_sem_aulas_diz_que_nao_ha(self, logado, aluno):
        assert "Nenhuma aula encontrada" in logado.get(url(aluno)).content.decode()

    def test_pagina_fora_do_intervalo_cai_na_ultima(self, logado, aluno, quinze):
        resposta = logado.get(url(aluno), {"page": 99})

        assert resposta.status_code == 200 and len(ids(resposta)) == 5

    def test_exige_login(self, client, aluno):
        resposta = client.get(url(aluno))

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))


class TestCaHis02Filtros:
    @pytest.fixture
    def variadas(self, professor, aluno):
        return {
            "r1": realizada(professor, aluno, date(2026, 6, 1)),
            "r2": realizada(professor, aluno, date(2026, 6, 10)),
            "f": nova_aula(professor, aluno, local(date(2026, 6, 5)), status="FALTA", tipo_falta="JUSTIFICADA"),
            "c": nova_aula(professor, aluno, local(date(2026, 6, 20)), status="CANCELADA", motivo_cancelamento="x"),
        }

    @pytest.mark.parametrize("situacao, chaves", [("REALIZADA", {"r1", "r2"}), ("FALTA", {"f"}), ("CANCELADA", {"c"}),
                                                    ("", {"r1", "r2", "f", "c"})])
    def test_filtro_por_situacao(self, logado, aluno, variadas, situacao, chaves):
        resposta = logado.get(url(aluno), {"situacao": situacao})

        assert set(ids(resposta)) == {variadas[c].pk for c in chaves}

    def test_filtro_por_periodo_e_inclusivo_nas_duas_pontas(self, logado, aluno, variadas):
        resposta = logado.get(url(aluno), {"de": "2026-06-05", "ate": "2026-06-10"})

        assert set(ids(resposta)) == {variadas["f"].pk, variadas["r2"].pk}  # 05/06 e 10/06 entram

    def test_a_ultima_hora_do_dia_final_ainda_entra_e_a_primeira_do_seguinte_nao(self, logado, professor, aluno):
        dentro = realizada(professor, aluno, date(2026, 6, 10), hora=23, ) 
        fora = nova_aula(professor, aluno, local(date(2026, 6, 11), 0, 5), status="REALIZADA",
                         conteudo_trabalhado=LONGO)

        resposta = logado.get(url(aluno), {"ate": "2026-06-10"})

        assert dentro.pk in ids(resposta) and fora.pk not in ids(resposta)

    def test_aula_exatamente_a_meia_noite_do_dia_seguinte_fica_de_fora(self, logado, professor, aluno):
        """A fronteira é exclusiva no instante 00:00:00 do dia seguinte ao fim do período."""
        no_limite = nova_aula(professor, aluno, local(date(2026, 6, 11), 0, 0), status="REALIZADA",
                              conteudo_trabalhado=LONGO)
        primeiro_instante = nova_aula(professor, aluno, local(date(2026, 6, 10), 0, 0), status="REALIZADA",
                                      conteudo_trabalhado=LONGO)

        resposta = logado.get(url(aluno), {"de": "2026-06-10", "ate": "2026-06-10"})

        assert ids(resposta) == [primeiro_instante.pk]
        assert no_limite.pk not in ids(resposta)

    def test_so_data_inicial(self, logado, aluno, variadas):
        assert set(ids(logado.get(url(aluno), {"de": "2026-06-11"}))) == {variadas["c"].pk}

    def test_situacao_e_periodo_juntos(self, logado, aluno, variadas):
        resposta = logado.get(url(aluno), {"situacao": "REALIZADA", "de": "2026-06-05"})

        assert ids(resposta) == [variadas["r2"].pk]

    def test_data_invalida_mostra_erro_e_nao_filtra_por_data(self, logado, aluno, variadas):
        resposta = logado.get(url(aluno), {"de": "31-31-2026", "situacao": "FALTA"})

        assert "data inicial válida" in resposta.content.decode()
        assert ids(resposta) == [variadas["f"].pk]  # a situação continua valendo

    def test_intervalo_invertido_mostra_erro_e_nao_filtra_por_data(self, logado, aluno, variadas):
        resposta = logado.get(url(aluno), {"de": "2026-06-20", "ate": "2026-06-01"})

        assert "A data final não pode ser anterior à data inicial" in resposta.content.decode()
        assert len(ids(resposta)) == 4

    def test_situacao_desconhecida_e_ignorada_com_erro(self, logado, aluno, variadas):
        resposta = logado.get(url(aluno), {"situacao": "AGENDADA"})

        assert resposta.status_code == 200
        assert all(a.status != "AGENDADA" for a in resposta.context["pagina"])


class TestCaHis03PaginacaoPreservaFiltros:
    def test_o_link_da_proxima_pagina_mantem_a_situacao_e_o_periodo(self, logado, professor, aluno):
        for i in range(15):
            nova_aula(professor, aluno, local(date(2026, 6, 1) + timedelta(days=i)), status="FALTA",
                      tipo_falta="JUSTIFICADA")
        realizada(professor, aluno, date(2026, 6, 2))

        resposta = logado.get(url(aluno), {"situacao": "FALTA", "de": "2026-06-01", "ate": "2026-06-30"})
        html = resposta.content.decode()
        proximo = next(l for l in html.split('href="') if "page=2" in l).split('"')[0]
        parametros = {k: v[0] for k, v in parse_qs(urlparse(proximo.replace("&amp;", "&")).query).items()}

        assert parametros == {"situacao": "FALTA", "de": "2026-06-01", "ate": "2026-06-30", "page": "2"}
        segunda = logado.get(url(aluno) + "?" + proximo.split("?", 1)[1].replace("&amp;", "&"))
        assert len(ids(segunda)) == 5 and all(a.status == "FALTA" for a in segunda.context["pagina"])

    def test_os_links_da_pagina_2_nao_acumulam_o_parametro_page(self, logado, professor, aluno):
        for i in range(25):
            nova_aula(professor, aluno, local(date(2026, 6, 1) + timedelta(days=i)), status="FALTA",
                      tipo_falta="JUSTIFICADA")

        html = logado.get(url(aluno), {"situacao": "FALTA", "page": 2}).content.decode()
        links = [l.split('"')[0].replace("&amp;", "&") for l in html.split('href="') if "page=" in l]

        assert len(links) == 2  # Anterior e Próxima
        for link in links:
            valores = parse_qs(urlparse(link).query)
            assert len(valores["page"]) == 1 and valores["situacao"] == ["FALTA"]
        assert {parse_qs(urlparse(l).query)["page"][0] for l in links} == {"1", "3"}

    def test_limpar_volta_ao_historico_sem_filtros(self, logado, aluno):
        assert f'href="{url(aluno)}"' in logado.get(url(aluno), {"situacao": "FALTA"}).content.decode()
