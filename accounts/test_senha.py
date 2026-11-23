"""
US-30318 — Alterar senha de acesso (CA-SENHA-01/02/03).
US-30317 — Solicitar recuperação de senha (CA-RSENHA-01/02/03).
"""
import re

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.test import Client
from django.urls import reverse

SENHA = "SenhaForte#2026"
NOVA = "OutraSenha#2027"
LOGIN = reverse("login")


@pytest.fixture
def ana(db):
    return User.objects.create_user(
        username="ana@exemplo.com", email="ana@exemplo.com", password=SENHA, first_name="Ana"
    )


@pytest.fixture
def ana_logada(client, ana):
    client.force_login(ana)
    return client


def entra(email, senha):
    return Client().post(LOGIN, {"username": email, "password": senha}).status_code == 302


class TestAlterarSenha:
    URL = reverse("accounts:alterar_senha")

    def test_cenario_troca_com_sucesso_e_continua_logada(self, ana_logada, ana):
        resposta = ana_logada.post(self.URL, {
            "old_password": SENHA, "new_password1": NOVA, "new_password2": NOVA})

        assert resposta.status_code == 302
        assert "Senha alterada" in ana_logada.get(resposta.url).content.decode()
        assert ana_logada.get(reverse("agenda:listar")).status_code == 200  # CA-SENHA-01: sessão mantida
        assert entra("ana@exemplo.com", NOVA)
        assert not entra("ana@exemplo.com", SENHA)

    def test_cenario_senha_atual_incorreta(self, ana_logada, ana):
        resposta = ana_logada.post(self.URL, {
            "old_password": "errada", "new_password1": NOVA, "new_password2": NOVA})

        assert resposta.status_code == 200
        assert "Senha atual incorreta" in resposta.content.decode()
        ana.refresh_from_db()
        assert ana.check_password(SENHA)  # CA-SENHA-02: a senha não mudou

    def test_a_nova_senha_segue_as_mesmas_regras_do_cadastro(self, ana_logada, ana):
        resposta = ana_logada.post(self.URL, {
            "old_password": SENHA, "new_password1": "12345678", "new_password2": "12345678"})

        assert "A senha não pode ser só numérica" in resposta.content.decode()
        ana.refresh_from_db()
        assert ana.check_password(SENHA)

    def test_confirmacao_diferente_e_recusada(self, ana_logada, ana):
        resposta = ana_logada.post(self.URL, {
            "old_password": SENHA, "new_password1": NOVA, "new_password2": "Diferente#1234"})

        assert resposta.status_code == 200
        ana.refresh_from_db()
        assert ana.check_password(SENHA)

    def test_exige_login(self, client, db):
        resposta = client.get(self.URL)

        assert resposta.status_code == 302
        assert resposta.url.startswith(LOGIN)

    def test_o_link_esta_no_menu(self, ana_logada):
        assert self.URL in ana_logada.get(reverse("dashboard:index")).content.decode()


class TestSolicitarRecuperacao:
    URL = reverse("accounts:redefinir_solicitar")

    def test_a_tela_abre_sem_login(self, client, db):
        assert client.get(self.URL).status_code == 200

    def test_cenario_e_mail_cadastrado_recebe_o_link(self, client, ana):
        resposta = client.post(self.URL, {"email": "ana@exemplo.com"})

        assert resposta.status_code == 302
        assert resposta.url == reverse("accounts:redefinir_enviado")
        assert len(mail.outbox) == 1
        mensagem = mail.outbox[0]
        assert mensagem.to == ["ana@exemplo.com"]
        assert "redefinição de senha" in mensagem.subject
        assert re.search(r"/conta/senha/redefinir/[\w-]+/[\w-]+/", mensagem.body)

    def test_a_pagina_de_confirmacao_diz_que_o_e_mail_foi_enviado(self, client, ana):
        html = client.post(self.URL, {"email": "ana@exemplo.com"}, follow=True).content.decode()

        assert "E-mail enviado" in html

    def test_cenario_e_mail_sem_conta_mesma_mensagem_e_nenhum_e_mail_enviado(self, client, ana):
        com_conta = client.post(self.URL, {"email": "ana@exemplo.com"}, follow=True)
        mail.outbox.clear()

        sem_conta = client.post(self.URL, {"email": "ninguem@exemplo.com"}, follow=True)

        assert mail.outbox == []  # CA-RSENHA-02
        assert "E-mail enviado" in sem_conta.content.decode()
        assert sem_conta.redirect_chain == com_conta.redirect_chain  # indistinguível de fora

    def test_o_e_mail_nao_diferencia_maiusculas(self, client, ana):
        client.post(self.URL, {"email": "ANA@Exemplo.com"})

        assert len(mail.outbox) == 1

    def test_conta_inativa_nao_recebe_e_mail(self, client, ana):
        ana.is_active = False
        ana.save()

        client.post(self.URL, {"email": "ana@exemplo.com"})

        assert mail.outbox == []

    def test_conta_sem_e_mail_nao_tem_como_recuperar(self, client, professor):
        client.post(self.URL, {"email": ""})

        assert mail.outbox == []


class TestRedefinirComOLinkDoEmail:
    @staticmethod
    def link(ana):
        Client().post(reverse("accounts:redefinir_solicitar"), {"email": ana.email})
        return re.search(r"https?://[^/]+(/conta/senha/redefinir/[\w-]+/[\w-]+/)", mail.outbox[-1].body).group(1)

    def test_fluxo_completo_define_a_nova_senha(self, ana):
        link = self.link(ana)
        navegador = Client()

        formulario = navegador.get(link, follow=True)  # o Django troca o token por uma URL interna
        assert formulario.status_code == 200
        assert "new_password1" in formulario.content.decode()
        resposta = navegador.post(formulario.redirect_chain[-1][0], {
            "new_password1": NOVA, "new_password2": NOVA})

        assert resposta.status_code == 302
        assert resposta.url == reverse("accounts:redefinir_concluido")
        assert entra("ana@exemplo.com", NOVA)
        assert not entra("ana@exemplo.com", SENHA)

    def test_cenario_link_ja_usado_e_invalido(self, ana):
        link = self.link(ana)
        navegador = Client()
        formulario = navegador.get(link, follow=True)
        navegador.post(formulario.redirect_chain[-1][0], {"new_password1": NOVA, "new_password2": NOVA})

        segunda_vez = Client().get(link, follow=True)  # CA-RSENHA-03

        html = segunda_vez.content.decode()
        assert "inválido ou expirou" in html
        assert "new_password1" not in html

    def test_link_adulterado_e_invalido(self, ana):
        resposta = Client().get("/conta/senha/redefinir/abc/token-falso/", follow=True)

        assert "inválido ou expirou" in resposta.content.decode()

    def test_a_nova_senha_segue_as_regras_de_validacao(self, ana):
        link = self.link(ana)
        navegador = Client()
        formulario = navegador.get(link, follow=True)

        resposta = navegador.post(formulario.redirect_chain[-1][0], {
            "new_password1": "12345678", "new_password2": "12345678"})

        assert resposta.status_code == 200
        assert "A senha não pode ser só numérica" in resposta.content.decode()
        assert entra("ana@exemplo.com", SENHA)  # a senha antiga continua valendo

    def test_a_pagina_final_leva_ao_login(self, client, db):
        html = client.get(reverse("accounts:redefinir_concluido")).content.decode()

        assert reverse("login") in html
