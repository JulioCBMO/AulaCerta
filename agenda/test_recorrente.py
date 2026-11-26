"""US-30334 — Criar agenda recorrente de aulas (CA-REC-01/02/03)."""
from datetime import date, timedelta
from unittest import mock

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from agenda import recorrencia
from agenda.apoio_s3 import (  # noqa: F401  (as fixtures entram pelo import)
    aluno, aluno_do_outro, com_contrato, criar_aluno, local, nova_aula, proxima_segunda)
from agenda.models import Aula
from contratos import servicos

URL = reverse("agenda:recorrente")


def dados(para, inicio, fim, **alteracoes):
    base = {
        "aluno": para.pk, "dias_semana": [1, 3], "horario": "14:00", "duracao_minutos": 60,
        "modalidade": "PRESENCIAL", "local": "Sala 2",
        "data_inicial": inicio.isoformat(), "data_final": fim.isoformat(),
    }
    base.update(alteracoes)
    return base


@pytest.fixture
def periodo():
    """Segunda a sábado de 4 semanas: terças e quintas dão exatamente 8 datas (como no BDD)."""
    segunda = proxima_segunda()
    return segunda, segunda + timedelta(days=26)


@pytest.fixture
def aluno_com_contrato(aluno):
    com_contrato(aluno)
    return aluno


class TestCaRec01GerarAulas:
    def test_a_tela_abre_com_os_dias_da_semana(self, logado, aluno_com_contrato):
        resposta = logado.get(URL)

        html = resposta.content.decode()
        assert resposta.status_code == 200
        for dia in ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"):
            assert dia in html

    def test_cenario_tercas_e_quintas_geram_8_aulas(self, logado, professor, aluno_com_contrato, periodo):
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert resposta.status_code == 302
        aulas = Aula.objects.order_by("data_hora_inicio")
        assert aulas.count() == 8
        assert {timezone.localtime(a.data_hora_inicio).weekday() for a in aulas} == {1, 3}
        assert all(timezone.localtime(a.data_hora_inicio).strftime("%H:%M") == "14:00" for a in aulas)
        assert all((a.status, a.duracao_minutos, a.modalidade, a.local, a.professor, a.aluno) ==
                   ("AGENDADA", 60, "PRESENCIAL", "Sala 2", professor, aluno_com_contrato) for a in aulas)
        assert "8 aulas criadas" in logado.get(resposta.url).content.decode()

    def test_depois_de_gerar_a_agenda_mensal_do_periodo_abre(self, logado, aluno_com_contrato, periodo):
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert resposta.url.startswith(reverse("agenda:listar"))
        assert "visao=mes" in resposta.url and inicio.isoformat() in resposta.url

    def test_uma_so_data_gera_uma_aula_no_singular(self, logado, aluno_com_contrato, periodo):
        inicio, _ = periodo

        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, inicio + timedelta(days=1)))  # seg-ter

        assert Aula.objects.count() == 1
        assert "1 aula criada." in logado.get(resposta.url).content.decode()

    def test_cada_dia_escolhido_e_respeitado(self, logado, aluno_com_contrato, periodo):
        inicio, fim = periodo

        logado.post(URL, dados(aluno_com_contrato, inicio, fim, dias_semana=[0, 2, 4]))

        assert {timezone.localtime(a.data_hora_inicio).weekday() for a in Aula.objects.all()} == {0, 2, 4}
        assert Aula.objects.count() == 12


class TestConflitosEMensagem:
    def test_cenario_um_conflito_cria_7_e_avisa_qual_data(self, logado, professor, aluno_com_contrato, periodo):
        inicio, fim = periodo
        quinta_da_2a_semana = inicio + timedelta(days=7 + 3)
        existente = nova_aula(professor, criar_aluno(professor, nome="Bruno", cpf="11122233344"),
                              local(quinta_da_2a_semana, 14))

        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert Aula.objects.filter(aluno=aluno_com_contrato).count() == 7
        esperado = f"1 aula não foi criada por conflito: {quinta_da_2a_semana:%d/%m} às 14:00"
        assert esperado in logado.get(resposta.url).content.decode()
        existente.refresh_from_db()
        assert existente.aluno.nome == "Bruno"  # a aula que já existia ficou intacta

    def test_sobreposicao_parcial_tambem_conflita(self, logado, professor, aluno_com_contrato, periodo):
        inicio, fim = periodo
        terca = inicio + timedelta(days=1)
        nova_aula(professor, criar_aluno(professor, nome="Bruno", cpf="11122233344"), local(terca, 14, 30))

        logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert Aula.objects.filter(aluno=aluno_com_contrato).count() == 7

    def test_varios_conflitos_sao_listados_no_plural(self):
        resultado = recorrencia.ResultadoRecorrencia(conflitos=[local(date(2026, 11, 12)), local(date(2026, 11, 19))])

        assert resultado.resumo_conflitos == "2 aulas não foram criadas por conflito: 12/11 às 14:00, 19/11 às 14:00"

    def test_sem_conflitos_nao_ha_mensagem_de_conflito(self):
        assert recorrencia.ResultadoRecorrencia().resumo_conflitos == ""

    def test_rodar_de_novo_nao_duplica_aulas(self, logado, aluno_com_contrato, periodo):
        inicio, fim = periodo
        logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert Aula.objects.count() == 8
        html = resposta.content.decode()
        assert resposta.status_code == 200  # nada novo: fica na tela para ajustar
        assert "8 aulas não foram criadas por conflito" in html
        assert "Nenhuma aula foi criada" in html

    def test_aula_de_outro_professor_nao_gera_conflito(self, logado, outro_professor, aluno_do_outro,
                                                        aluno_com_contrato, periodo):
        inicio, fim = periodo
        nova_aula(outro_professor, aluno_do_outro, local(inicio + timedelta(days=1), 14))

        logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert Aula.objects.filter(aluno=aluno_com_contrato).count() == 8

    def test_aula_cancelada_nao_gera_conflito(self, logado, professor, aluno_com_contrato, periodo):
        inicio, fim = periodo
        nova_aula(professor, criar_aluno(professor, nome="Bruno", cpf="11122233344"),
                  local(inicio + timedelta(days=1), 14), status=Aula.Status.CANCELADA)

        logado.post(URL, dados(aluno_com_contrato, inicio, fim))

        assert Aula.objects.filter(aluno=aluno_com_contrato).count() == 8


class TestCaRec02Contrato:
    def test_cenario_sem_contrato_vigente_nada_e_criado(self, logado, aluno, periodo):
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno, inicio, fim))

        assert resposta.status_code == 200
        assert "É preciso um contrato vigente" in resposta.content.decode()
        assert not Aula.objects.exists()

    def test_contrato_encerrado_nao_vale(self, logado, aluno, periodo):
        contrato = com_contrato(aluno)
        servicos.encerrar_contrato(contrato, data_fim=date(2026, 6, 30), motivo="Fim")
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno, inicio, fim))

        assert "É preciso um contrato vigente" in resposta.content.decode()
        assert not Aula.objects.exists()

    def test_periodo_nao_pode_comecar_antes_do_contrato(self, logado, aluno, periodo):
        inicio, fim = periodo
        com_contrato(aluno, inicio=inicio + timedelta(days=3))

        resposta = logado.post(URL, dados(aluno, inicio, fim))

        assert "a partir do início do contrato" in resposta.content.decode()
        assert (inicio + timedelta(days=3)).strftime("%d/%m/%Y") in resposta.content.decode()
        assert not Aula.objects.exists()

    def test_periodo_comecando_no_dia_do_contrato_e_aceito(self, logado, aluno, periodo):
        inicio, fim = periodo
        com_contrato(aluno, inicio=inicio)

        logado.post(URL, dados(aluno, inicio, fim))

        assert Aula.objects.count() == 8


class TestCaRec03LimitesEDatas:
    def test_data_final_antes_da_inicial(self, logado, aluno_com_contrato, periodo):
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno_com_contrato, fim, inicio))

        assert "A data final não pode ser anterior à data inicial" in resposta.content.decode()
        assert not Aula.objects.exists()

    def test_periodo_de_366_dias_e_o_maximo(self, aluno_com_contrato, professor):
        inicio = proxima_segunda()
        base = dict(professor=professor, aluno=aluno_com_contrato, dias_semana=[0], horario=local(inicio).time(),
                    duracao_minutos=60, modalidade="PRESENCIAL", data_inicial=inicio)

        ok = recorrencia.gerar_agenda_recorrente(**base, data_final=inicio + timedelta(days=365))
        with pytest.raises(ValidationError) as erro:
            recorrencia.gerar_agenda_recorrente(**base, data_final=inicio + timedelta(days=366))

        assert len(ok.criadas) == 53
        assert "não pode passar de 366 dias" in str(erro.value)

    def test_nenhuma_data_cai_nos_dias_escolhidos(self, logado, aluno_com_contrato, periodo):
        inicio, _ = periodo  # só segunda e terça
        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, inicio + timedelta(days=1), dias_semana=[5]))

        assert "Nenhuma data do período cai nos dias escolhidos" in resposta.content.decode()

    def test_datas_que_ja_passaram_nao_sao_criadas_e_sao_avisadas(self, logado, professor, aluno_com_contrato):
        hoje = timezone.localdate()
        dias = [d for d in range(7) if d != hoje.weekday()]  # evita a fronteira de "hoje"
        resposta = logado.post(URL, dados(aluno_com_contrato, hoje - timedelta(days=7), hoje + timedelta(days=7),
                                          dias_semana=dias))

        aulas = Aula.objects.all()
        assert aulas.count() > 0
        assert all(a.data_hora_inicio > timezone.now() for a in aulas)  # nenhuma retroativa
        html = logado.get(resposta.url).content.decode()
        assert "já passou" in html and "não foi" in html

    def test_so_passado_nao_cria_nada(self, logado, aluno_com_contrato):
        hoje = timezone.localdate()
        resposta = logado.post(URL, dados(aluno_com_contrato, hoje - timedelta(days=10), hoje - timedelta(days=3),
                                          dias_semana=[0, 1, 2, 3, 4, 5, 6]))

        assert resposta.status_code == 200
        assert not Aula.objects.exists()
        assert "Nenhuma aula foi criada" in resposta.content.decode()

    @pytest.mark.parametrize("campo, valor", [
        ("dias_semana", []), ("horario", ""), ("horario", "25:99"), ("duracao_minutos", "0"),
        ("duracao_minutos", "481"), ("data_inicial", ""), ("data_final", "amanhã"), ("aluno", ""),
    ])
    def test_campos_invalidos_nao_criam_nada(self, logado, aluno_com_contrato, periodo, campo, valor):
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno_com_contrato, inicio, fim, **{campo: valor}))

        assert resposta.status_code == 200
        assert not Aula.objects.exists()


class TestAlunosEIsolamento:
    def test_aluno_inativo_nao_aparece_na_lista(self, logado, professor, aluno):
        criar_aluno(professor, nome="Inativo", cpf="55566677788", situacao="INATIVO")

        html = logado.get(URL).content.decode()

        assert "Inativo" not in html and "Maria Silva" in html

    def test_aluno_inativo_forcado_e_recusado(self, logado, professor, periodo):
        inativo = criar_aluno(professor, nome="Inativo", cpf="55566677788")
        com_contrato(inativo)  # o contrato só pode ser criado com o aluno ativo...
        inativo.situacao = "INATIVO"
        inativo.save()         # ...e o aluno é inativado depois (CA-ALT-02)
        inicio, fim = periodo

        resposta = logado.post(URL, dados(inativo, inicio, fim))

        assert resposta.status_code == 200 and not Aula.objects.exists()

    def test_aluno_de_outro_professor_e_recusado(self, logado, aluno_do_outro, periodo):
        com_contrato(aluno_do_outro)
        inicio, fim = periodo

        resposta = logado.post(URL, dados(aluno_do_outro, inicio, fim))

        assert resposta.status_code == 200 and not Aula.objects.exists()

    def test_o_servico_tambem_recusa_aluno_de_outro_professor(self, professor, aluno_do_outro, periodo):
        inicio, fim = periodo
        with pytest.raises(ValidationError):
            recorrencia.gerar_agenda_recorrente(
                professor=professor, aluno=aluno_do_outro, dias_semana=[1], horario=local(inicio).time(),
                duracao_minutos=60, modalidade="PRESENCIAL", data_inicial=inicio, data_final=fim)

    def test_exige_login(self, client, db):
        resposta = client.get(URL)

        assert resposta.status_code == 302 and resposta.url.startswith(reverse("login"))

    def test_a_agenda_oferece_o_botao_agenda_recorrente(self, logado):
        assert URL in logado.get(reverse("agenda:listar")).content.decode()


class TestAtomicidade:
    def test_erro_inesperado_em_uma_ocorrencia_desfaz_tudo(self, professor, aluno_com_contrato, periodo):
        inicio, fim = periodo
        original = Aula.full_clean
        chamadas = {"n": 0}

        def falha_na_terceira(self, *a, **k):
            chamadas["n"] += 1
            if chamadas["n"] == 3:
                raise ValidationError({"duracao_minutos": ["erro inesperado"]})
            return original(self, *a, **k)

        with mock.patch.object(Aula, "full_clean", falha_na_terceira):
            with pytest.raises(ValidationError):
                recorrencia.gerar_agenda_recorrente(
                    professor=professor, aluno=aluno_com_contrato, dias_semana=[1, 3], horario=local(inicio).time(),
                    duracao_minutos=60, modalidade="PRESENCIAL", data_inicial=inicio, data_final=fim)

        assert not Aula.objects.exists()
