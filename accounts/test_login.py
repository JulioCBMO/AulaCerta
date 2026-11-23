"""
US-30315 — Realizar login no sistema (CA-LOGIN-01/02/03).
US-30316 — Encerrar sessão do usuário (CA-SAIR-01/02).
"""
import pytest
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.urls import reverse

from accounts.backends import EmailOuUsuarioBackend

LOGIN = reverse("login")
SENHA = "SenhaForte#2026"


@pytest.fixture
def ana(db):
    return User.objects.create_user(
        username="ana@exemplo.com", email="ana@exemplo.com", password=SENHA, first_name="Ana"
    )


class TestCaLogin01EntraComEmailOuUsuario:
    def test_cenario_login_com_e_mail(self, client, ana):
        resposta = client.post(LOGIN, {"username": "ana@exemplo.com", "password": SENHA})

        assert resposta.status_code == 302
        assert resposta.url == reverse("dashboard:index")
        assert client.session["_auth_user_id"] == str(ana.pk)

    def test_login_com_nome_de_usuario_continua_funcionando(self, client, professor):
        resposta = client.post(LOGIN, {"username": "prof1", "password": "senha123"})

        assert resposta.status_code == 302
        assert client.session["_auth_user_id"] == str(professor.pk)

    @pytest.mark.parametrize("digitado", ["ANA@EXEMPLO.COM", "Ana@Exemplo.com", "  ana@exemplo.com  "])
    def test_o_e_mail_nao_diferencia_maiusculas(self, client, ana, digitado):
        resposta = client.post(LOGIN, {"username": digitado, "password": SENHA})

        assert resposta.status_code == 302

    def test_entra_pelo_e_mail_mesmo_quando_o_usuario_e_outro_texto(self, client, db):
        """Conta antiga (ex.: criada pelo admin) com usuário 'julio' e e-mail separado."""
        julio = User.objects.create_user(username="julio", email="julio@gmail.com", password=SENHA)

        resposta = client.post(LOGIN, {"username": "julio@gmail.com", "password": SENHA})

        assert resposta.status_code == 302
        assert client.session["_auth_user_id"] == str(julio.pk)

    def test_dois_cadastros_com_o_mesmo_e_mail_nao_entram_por_e_mail(self, client, db):
        """Dado legado ambíguo: recusa em vez de adivinhar a conta."""
        User.objects.create_user(username="a", email="dup@exemplo.com", password=SENHA)
        User.objects.create_user(username="b", email="dup@exemplo.com", password=SENHA)

        resposta = client.post(LOGIN, {"username": "dup@exemplo.com", "password": SENHA})

        assert resposta.status_code == 200
        assert "_auth_user_id" not in client.session


class TestCaLogin02MensagemUnica:
    def test_cenario_senha_incorreta(self, client, ana):
        resposta = client.post(LOGIN, {"username": "ana@exemplo.com", "password": "errada"})

        assert resposta.status_code == 200
        assert "Usuário ou senha inválidos" in resposta.content.decode()
        assert "_auth_user_id" not in client.session

    def test_e_mail_inexistente_da_a_mesma_mensagem(self, client, ana):
        certa = client.post(LOGIN, {"username": "ana@exemplo.com", "password": "errada"})
        inexistente = client.post(LOGIN, {"username": "ninguem@exemplo.com", "password": "errada"})

        assert "Usuário ou senha inválidos" in inexistente.content.decode()
        # não revela se o e-mail existe: as duas respostas dizem o mesmo
        assert certa.content.decode().count("Usuário ou senha inválidos") == \
               inexistente.content.decode().count("Usuário ou senha inválidos")

    def test_conta_inativa_nao_entra_e_recebe_a_mesma_mensagem(self, client, ana):
        ana.is_active = False
        ana.save()

        resposta = client.post(LOGIN, {"username": "ana@exemplo.com", "password": SENHA})

        assert "Usuário ou senha inválidos" in resposta.content.decode()
        assert "_auth_user_id" not in client.session

    def test_campos_vazios_nao_entram(self, client, ana):
        resposta = client.post(LOGIN, {"username": "", "password": ""})

        assert resposta.status_code == 200
        assert "_auth_user_id" not in client.session


class TestCaLogin03VoltaParaAPaginaPedida:
    def test_pagina_protegida_leva_ao_login_com_next(self, client, db):
        resposta = client.get(reverse("agenda:listar"))

        assert resposta.status_code == 302
        assert resposta.url == f"{LOGIN}?next={reverse('agenda:listar')}"

    def test_cenario_depois_de_entrar_volta_para_a_pagina_pedida(self, client, ana):
        destino = reverse("agenda:listar")

        resposta = client.post(f"{LOGIN}?next={destino}", {"username": "ana@exemplo.com", "password": SENHA})

        assert resposta.status_code == 302
        assert resposta.url == destino

    def test_next_para_outro_site_e_ignorado(self, client, ana):
        resposta = client.post(
            f"{LOGIN}?next=https://site-malicioso.example/", {"username": "ana@exemplo.com", "password": SENHA}
        )

        assert resposta.url == reverse("dashboard:index")


class TestBackend:
    def test_authenticate_aceita_e_mail(self, ana):
        assert EmailOuUsuarioBackend().authenticate(None, username="ana@exemplo.com", password=SENHA) == ana

    def test_authenticate_via_django_usa_o_backend_configurado(self, ana):
        assert authenticate(username="ana@exemplo.com", password=SENHA) == ana

    def test_authenticate_recusa_senha_errada(self, ana):
        assert authenticate(username="ana@exemplo.com", password="errada") is None

    def test_authenticate_sem_senha_ou_usuario_devolve_none(self, ana):
        assert EmailOuUsuarioBackend().authenticate(None, username=None, password=SENHA) is None
        assert EmailOuUsuarioBackend().authenticate(None, username="ana@exemplo.com", password=None) is None

    def test_texto_sem_arroba_nao_procura_por_e_mail(self, db):
        User.objects.create_user(username="x", email="ana", password=SENHA)

        assert authenticate(username="ana", password=SENHA) is None


class TestSairDoSistema:
    def test_cenario_sair_leva_ao_login(self, logado):
        resposta = logado.post(reverse("logout"))

        assert resposta.status_code == 302
        assert resposta.url == reverse("login")
        assert "_auth_user_id" not in logado.session

    def test_ca_sair_01_depois_de_sair_as_paginas_pedem_login_de_novo(self, logado):
        logado.post(reverse("logout"))

        for rota in ("dashboard:index", "alunos:listar", "agenda:listar", "financeiro:mensalidades"):
            resposta = logado.get(reverse(rota))
            assert resposta.status_code == 302, rota
            assert resposta.url.startswith(LOGIN), rota

    def test_ca_sair_02_sair_exige_post(self, logado):
        resposta = logado.get(reverse("logout"))

        assert resposta.status_code == 405
        assert "_auth_user_id" in logado.session  # um GET (ex.: link externo) não derruba a sessão

    def test_o_botao_sair_esta_no_menu(self, logado):
        html = logado.get(reverse("dashboard:index")).content.decode()

        assert f'action="{reverse("logout")}"' in html
        assert "Sair" in html
