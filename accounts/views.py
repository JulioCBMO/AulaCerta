from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.messages.views import SuccessMessageMixin
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from config.http import dados_do_post
from .forms import (
    CadastroForm,
    LoginForm,
    PerfilForm,
    PreferenciasForm,
    SenhaAlterarForm,
    SolicitarRedefinicaoForm,
)

BACKEND = "accounts.backends.EmailOuUsuarioBackend"


class EntrarView(auth_views.LoginView):
    """US-30315. O parâmetro ?next= leva o professor de volta à página pedida (CA-LOGIN-03)."""

    form_class = LoginForm
    template_name = "registration/login.html"


# ---------------------------------------------------------------- US-30313
def criar_conta(request):
    """Cria a conta e já entra no sistema, com a conta vazia (CA-CONTA-03)."""
    if request.user.is_authenticated:
        return redirect("dashboard:index")

    form = CadastroForm(dados_do_post(request))
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                usuario = form.salvar()
        except IntegrityError:  # duas contas com o mesmo e-mail ao mesmo tempo
            form.add_error("email", "Já existe uma conta com este e-mail.")
        else:
            login(request, usuario, backend=BACKEND)
            messages.success(request, "Conta criada com sucesso. Bem-vindo(a) ao AulaCerta!")
            return redirect("dashboard:index")
    return render(request, "accounts/criar_conta.html", {"form": form})


# ---------------------------------------------------------------- US-30314
@login_required
def perfil(request):
    form = PerfilForm(dados_do_post(request), usuario=request.user)
    if request.method == "POST" and form.is_valid():
        form.salvar()
        messages.success(request, "Perfil atualizado.")
        return redirect("accounts:perfil")
    return render(request, "accounts/perfil.html", {"form": form})


# ---------------------------------------------------------------- US-30319 / 30320
@login_required
def preferencias(request):
    """Tela de leitura das preferências (US-30319)."""
    return render(request, "accounts/preferencias.html", {"professor": request.user.professor})


@login_required
def editar_preferencias(request):
    """Edição das preferências, com validações (US-30320)."""
    form = PreferenciasForm(dados_do_post(request), instance=request.user.professor)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Preferências atualizadas.")
        return redirect("accounts:preferencias")
    return render(request, "accounts/preferencias_editar.html", {"form": form})


# ---------------------------------------------------------------- US-30318
class AlterarSenhaView(SuccessMessageMixin, auth_views.PasswordChangeView):
    """PasswordChangeView mantém o professor logado após a troca (CA-SENHA-01)."""

    form_class = SenhaAlterarForm
    template_name = "accounts/alterar_senha.html"
    success_url = reverse_lazy("accounts:perfil")
    success_message = "Senha alterada."


# ---------------------------------------------------------------- US-30317
class SolicitarRedefinicaoView(auth_views.PasswordResetView):
    form_class = SolicitarRedefinicaoForm
    template_name = "accounts/redefinir_solicitar.html"
    email_template_name = "accounts/email/redefinir_senha.txt"
    subject_template_name = "accounts/email/redefinir_assunto.txt"
    success_url = reverse_lazy("accounts:redefinir_enviado")


class RedefinicaoEnviadaView(auth_views.PasswordResetDoneView):
    template_name = "accounts/redefinir_enviado.html"


class NovaSenhaView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/redefinir_nova_senha.html"
    success_url = reverse_lazy("accounts:redefinir_concluido")


class RedefinicaoConcluidaView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/redefinir_concluido.html"
