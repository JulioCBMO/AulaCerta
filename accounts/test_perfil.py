"""US-30314 — Completar dados do perfil do professor (CA-PERFIL-01/02)."""
import pytest
from django.contrib.auth.models import User
from django.urls import reverse

URL = reverse("accounts:perfil")
SENHA = "SenhaForte#2026"


@pytest.fixture
def ana(db):
    return User.objects.create_user(
        username="ana@exemplo.com", email="ana@exemplo.com", password=SENHA, first_name="Ana"
    )


@pytest.fixture
def ana_logada(client, ana):
    client.force_login(ana)
    return client


def dados(**alteracoes):
    base = {"nome": "Ana Souza", "email": "ana@exemplo.com", "telefone": "", "cidade": "", "disciplinas": ""}
    base.update(alteracoes)
    return base


class TestCaPerfil01CompletarDados:
    def test_a_tela_mostra_os_dados_atuais(self, ana_logada):
        html = ana_logada.get(URL).content.decode()

        assert 'value="Ana"' in html
        assert 'value="ana@exemplo.com"' in html

    def test_cenario_completar_telefone_cidade_e_disciplinas(self, ana_logada, ana):
        resposta = ana_logada.post(
            URL, dados(telefone="83999990000", cidade="João Pessoa", disciplinas="Matemática, Física")
        )

        assert resposta.status_code == 302
        ana.refresh_from_db()
        assert ana.professor.telefone == "83999990000"
        assert ana.professor.cidade == "João Pessoa"
        assert ana.professor.disciplinas == "Matemática, Física"
        assert ana.first_name == "Ana Souza"
        assert "Perfil atualizado" in ana_logada.get(URL).content.decode()

    def test_os_dados_salvos_voltam_preenchidos(self, ana_logada):
        ana_logada.post(URL, dados(telefone="83999990000", cidade="João Pessoa"))

        html = ana_logada.get(URL).content.decode()

        assert 'value="83999990000"' in html
        assert 'value="João Pessoa"' in html

    def test_os_campos_do_perfil_sao_opcionais(self, ana_logada, ana):
        resposta = ana_logada.post(URL, dados())

        assert resposta.status_code == 302

    def test_espacos_do_nome_sao_normalizados(self, ana_logada, ana):
        ana_logada.post(URL, dados(nome="  Ana    Maria  "))

        ana.refresh_from_db()
        assert ana.first_name == "Ana Maria"

    def test_so_enxerga_e_altera_o_proprio_perfil(self, client, ana, professor):
        client.force_login(professor)

        client.post(URL, dados(nome="Invasor", email="", telefone="1"))

        ana.refresh_from_db()
        assert ana.first_name == "Ana"
        assert ana.professor.telefone == ""

    def test_exige_login(self, client, db):
        resposta = client.get(URL)

        assert resposta.status_code == 302
        assert resposta.url.startswith(reverse("login"))


class TestCaPerfil02EmailUnico:
    def test_cenario_e_mail_de_outro_professor_e_recusado_e_nada_muda(self, ana_logada, ana):
        User.objects.create_user(username="bia", email="bia@exemplo.com", password=SENHA)

        resposta = ana_logada.post(URL, dados(email="bia@exemplo.com", telefone="83988887777"))

        assert resposta.status_code == 200
        assert "Já existe uma conta com este email" in resposta.content.decode()
        ana.refresh_from_db()
        assert ana.email == "ana@exemplo.com"
        assert ana.professor.telefone == ""  # nada foi gravado

    def test_a_comparacao_ignora_maiusculas(self, ana_logada, ana):
        User.objects.create_user(username="bia", email="bia@exemplo.com", password=SENHA)

        resposta = ana_logada.post(URL, dados(email="BIA@Exemplo.com"))

        assert "Já existe uma conta com este email" in resposta.content.decode()

    def test_manter_o_proprio_e_mail_nao_e_conflito(self, ana_logada):
        resposta = ana_logada.post(URL, dados(telefone="83999990000"))

        assert resposta.status_code == 302

    def test_trocar_para_um_e_mail_livre_atualiza_tambem_o_usuario_de_entrada(self, ana_logada, ana, client):
        ana_logada.post(URL, dados(email="ana.nova@exemplo.com"))

        ana.refresh_from_db()
        assert ana.email == "ana.nova@exemplo.com"
        assert ana.username == "ana.nova@exemplo.com"
        # entra com o e-mail novo; o antigo deixou de valer
        from django.test import Client
        outro = Client()
        assert outro.post(reverse("login"), {"username": "ana.nova@exemplo.com", "password": SENHA}).status_code == 302
        assert Client().post(reverse("login"), {"username": "ana@exemplo.com", "password": SENHA}).status_code == 200

    def test_quem_entra_por_um_usuario_diferente_do_e_mail_mantem_o_usuario(self, client, db):
        julio = User.objects.create_user(username="julio", email="julio@gmail.com", password=SENHA)
        client.force_login(julio)

        client.post(URL, dados(nome="Júlio", email="julio.novo@gmail.com"))

        julio.refresh_from_db()
        assert julio.username == "julio"
        assert julio.email == "julio.novo@gmail.com"

    def test_nao_deixa_apagar_o_e_mail_de_quem_ja_tem(self, ana_logada, ana):
        resposta = ana_logada.post(URL, dados(email=""))

        assert resposta.status_code == 200
        assert "Informe um e-mail" in resposta.content.decode()
        ana.refresh_from_db()
        assert ana.email == "ana@exemplo.com"

    def test_conta_sem_e_mail_pode_salvar_o_perfil_sem_informar_um(self, client, professor):
        client.force_login(professor)

        resposta = client.post(URL, dados(nome="Prof", email="", cidade="Recife"))

        assert resposta.status_code == 302
        professor.professor.refresh_from_db()
        assert professor.professor.cidade == "Recife"

    def test_e_mail_com_formato_invalido_e_recusado(self, ana_logada):
        resposta = ana_logada.post(URL, dados(email="sem-arroba"))

        assert resposta.status_code == 200
