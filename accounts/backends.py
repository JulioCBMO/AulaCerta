from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOuUsuarioBackend(ModelBackend):
    """
    US-30315 / CA-LOGIN-01: o professor entra com o e-mail ou com o nome de usuário.

    O nome de usuário continua funcionando exatamente como antes (contas criadas
    pelo admin ou por `createsuperuser`). Se o texto informado não bate com
    nenhum usuário e parece um e-mail, tenta-se achar a conta por e-mail, sem
    diferenciar maiúsculas de minúsculas. Se houver mais de uma conta com o mesmo
    e-mail (só possível em dados legados), o login por e-mail é recusado em vez
    de adivinhar qual é a conta certa.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        usuario = super().authenticate(request, username=username, password=password, **kwargs)
        if usuario is not None or not username or password is None or "@" not in username:
            return usuario

        UserModel = get_user_model()
        candidatos = list(UserModel._default_manager.filter(email__iexact=username.strip())[:2])
        if len(candidatos) == 1:
            candidato = candidatos[0]
            if candidato.check_password(password) and self.user_can_authenticate(candidato):
                return candidato
        else:
            # Mesmo custo de uma verificação de senha, para não revelar por tempo
            # de resposta se o e-mail existe.
            UserModel().set_password(password)
        return None
