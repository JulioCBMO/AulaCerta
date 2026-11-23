"""
US-30313 — Criar cadastro básico do professor.

CA-CONTA-01: e-mail único.
CA-CONTA-02: senha validada e guardada com hash.
CA-CONTA-03: ao concluir, o professor já entra no sistema, com a conta vazia.
"""
from unittest import mock

import pytest
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.urls import reverse

from accounts.models import Professor
from alunos.models import Aluno

URL = reverse("accounts:criar")


def dados(**alteracoes):
    base = {
        "nome": "Ana Souza", "email": "ana@exemplo.com",
        "password1": "SenhaForte#2026", "password2": "SenhaForte#2026",
    }
    base.update(alteracoes)
    return base


class TestCenarioCriarConta:
    def test_a_tela_de_cadastro_abre_sem_login(self, client):
        resposta = client.get(URL)

        assert resposta.status_code == 200
        html = resposta.content.decode()
        for campo in ("nome", "email", "password1", "password2"):
            assert f'name="{campo}"' in html

    def test_cenario_cadastro_com_sucesso_entra_no_painel(self, client, db):
        resposta = client.post(URL, dados())

        assert resposta.status_code == 302
        assert resposta.url == reverse("dashboard:index")
        usuario = User.objects.get(email="ana@exemplo.com")
        assert usuario.first_name == "Ana Souza"
        assert client.session["_auth_user_id"] == str(usuario.pk)  # CA-CONTA-03: já está logada
        assert "Bem-vindo" in client.get(resposta.url).content.decode()

    def test_a_conta_nasce_com_o_perfil_e_as_preferencias_padrao(self, client, db):
        client.post(URL, dados())

        professor = Professor.objects.get(user__email="ana@exemplo.com")
        assert professor.antecedencia_minima_cancelamento_horas == 24
        assert professor.dia_vencimento_padrao == 10
        assert professor.valor_hora_padrao is None

    def test_o_e_mail_serve_de_usuario_e_e_guardado_em_minusculas(self, client, db):
        client.post(URL, dados(email="  Ana@Exemplo.COM "))

        usuario = User.objects.get(first_name="Ana Souza")
        assert usuario.email == "ana@exemplo.com"
        assert usuario.username == "ana@exemplo.com"

    def test_o_nome_tem_os_espacos_normalizados(self, client, db):
        client.post(URL, dados(nome="  Ana    Souza  "))

        assert User.objects.get().first_name == "Ana Souza"

    def test_ca_conta_02_a_senha_e_guardada_com_hash(self, client, db):
        client.post(URL, dados())

        usuario = User.objects.get()
        assert usuario.password != "SenhaForte#2026"
        assert "$" in usuario.password  # formato algoritmo$salt$hash
        assert usuario.check_password("SenhaForte#2026")

    def test_ca_conta_03_a_conta_nova_nao_ve_dados_de_outro_professor(self, client, professor):
        Aluno.objects.create(
            professor=professor, nome="Aluno Alheio", cpf="12345678901", telefone="83999999999"
        )

        client.post(URL, dados())
        html = client.get(reverse("alunos:listar")).content.decode()

        assert "Aluno Alheio" not in html
        assert "Nenhum aluno" in html

    def test_quem_ja_esta_logado_e_levado_ao_painel(self, logado):
        resposta = logado.get(URL)

        assert resposta.status_code == 302
        assert resposta.url == reverse("dashboard:index")


class TestCaConta01EmailUnico:
    def test_cenario_e_mail_ja_cadastrado_e_recusado(self, client, db):
        User.objects.create_user(username="x", email="ana@exemplo.com", password="Qualquer#123")

        resposta = client.post(URL, dados())

        assert resposta.status_code == 200
        assert "Já existe uma conta com este e-mail" in resposta.content.decode()
        assert User.objects.count() == 1

    @pytest.mark.parametrize("variacao", ["ANA@EXEMPLO.COM", "Ana@Exemplo.com", " ana@exemplo.com "])
    def test_a_comparacao_ignora_maiusculas_e_espacos(self, client, db, variacao):
        User.objects.create_user(username="x", email="ana@exemplo.com", password="Qualquer#123")

        resposta = client.post(URL, dados(email=variacao))

        assert "Já existe uma conta com este e-mail" in resposta.content.decode()

    def test_e_mail_igual_ao_nome_de_usuario_de_outra_conta_tambem_conta_como_em_uso(self, client, db):
        User.objects.create_user(username="ana@exemplo.com", password="Qualquer#123")

        resposta = client.post(URL, dados())

        assert "Já existe uma conta com este e-mail" in resposta.content.decode()

    def test_duas_contas_ao_mesmo_tempo_nao_geram_erro_500(self, client, db):
        """Corrida entre dois cadastros: o banco recusa o segundo e a tela explica."""
        with mock.patch("accounts.forms.CadastroForm.salvar", side_effect=IntegrityError):
            resposta = client.post(URL, dados())

        assert resposta.status_code == 200
        assert "Já existe uma conta com este e-mail" in resposta.content.decode()


class TestCaConta02Senha:
    def test_cenario_senha_so_numerica_e_recusada(self, client, db):
        resposta = client.post(URL, dados(password1="12345678", password2="12345678"))

        assert resposta.status_code == 200
        assert "A senha não pode ser só numérica" in resposta.content.decode()
        assert not User.objects.exists()

    def test_senha_curta_e_recusada(self, client, db):
        resposta = client.post(URL, dados(password1="Ab1#", password2="Ab1#"))

        assert "pelo menos 8 caracteres" in resposta.content.decode()
        assert not User.objects.exists()

    def test_senha_muito_comum_e_recusada(self, client, db):
        resposta = client.post(URL, dados(password1="password", password2="password"))

        assert "muito comum" in resposta.content.decode()
        assert not User.objects.exists()

    def test_senha_parecida_com_os_dados_da_conta_e_recusada(self, client, db):
        resposta = client.post(
            URL, dados(email="anasouza@exemplo.com", password1="anasouza1", password2="anasouza1")
        )

        assert resposta.status_code == 200
        assert not User.objects.exists()

    def test_senhas_diferentes_sao_recusadas(self, client, db):
        resposta = client.post(URL, dados(password2="OutraSenha#2026"))

        assert "As senhas não coincidem" in resposta.content.decode()
        assert not User.objects.exists()


class TestCamposObrigatorios:
    @pytest.mark.parametrize("campo", ["nome", "email", "password1", "password2"])
    def test_campo_em_branco_impede_o_cadastro(self, client, db, campo):
        resposta = client.post(URL, dados(**{campo: ""}))

        assert resposta.status_code == 200
        assert not User.objects.exists()

    def test_e_mail_com_formato_invalido_e_recusado(self, client, db):
        resposta = client.post(URL, dados(email="isso-nao-e-email"))

        assert resposta.status_code == 200
        assert not User.objects.exists()

    def test_nome_so_com_espacos_e_recusado(self, client, db):
        resposta = client.post(URL, dados(nome="     "))

        assert resposta.status_code == 200
        assert not User.objects.exists()


def test_a_tela_de_login_oferece_criar_conta_e_esqueci_a_senha(client, db):
    html = client.get(reverse("login")).content.decode()

    assert reverse("accounts:criar") in html
    assert reverse("accounts:redefinir_solicitar") in html
