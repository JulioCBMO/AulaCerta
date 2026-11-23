import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q

from .models import MSG_DIA_VENCIMENTO, Professor

User = get_user_model()

# A especificação escreve "e-mail" no cadastro (US-30313) e "email" no perfil
# (US-30314); cada mensagem segue o texto literal do cenário BDD correspondente.
MSG_EMAIL_EM_USO_CADASTRO = "Já existe uma conta com este e-mail."
MSG_EMAIL_EM_USO_PERFIL = "Já existe uma conta com este email."


def email_em_uso(email, excluir_pk=None):
    """O e-mail identifica a conta: conta como em uso se for e-mail OU nome de usuário de outro."""
    consulta = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email))
    if excluir_pk:
        consulta = consulta.exclude(pk=excluir_pk)
    return consulta.exists()


def _estilizar(form):
    for campo in form.fields.values():
        campo.widget.attrs.setdefault("class", "form-control")


# ---------------------------------------------------------------- US-30313
class CadastroForm(forms.Form):
    """Cria a conta do professor: nome, e-mail único e senha validada (CA-CONTA-01/02)."""

    nome = forms.CharField(label="Nome", max_length=150)
    email = forms.EmailField(label="E-mail", max_length=150)
    password1 = forms.CharField(label="Senha", strip=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmar senha", strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)
        self.fields["nome"].widget.attrs["autofocus"] = True
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"

    def clean_nome(self):
        nome = re.sub(r"\s+", " ", self.cleaned_data["nome"]).strip()
        if not nome:
            raise ValidationError("Informe o seu nome.")
        return nome

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if email_em_uso(email):
            raise ValidationError(MSG_EMAIL_EM_USO_CADASTRO)
        return email

    def clean(self):
        dados = super().clean()
        senha, confirmacao = dados.get("password1"), dados.get("password2")
        if senha and confirmacao and senha != confirmacao:
            self.add_error("password2", "As senhas não coincidem.")
        elif senha:
            usuario_provisorio = User(
                username=dados.get("email", ""), email=dados.get("email", ""),
                first_name=dados.get("nome", ""),
            )
            try:
                validate_password(senha, user=usuario_provisorio)
            except ValidationError as erro:
                self.add_error("password1", erro)
        return dados

    def salvar(self):
        email = self.cleaned_data["email"]
        return User.objects.create_user(
            username=email,
            email=email,
            password=self.cleaned_data["password1"],
            first_name=self.cleaned_data["nome"][:150],
        )


# ---------------------------------------------------------------- US-30315
class LoginForm(AuthenticationForm):
    """Login por e-mail ou usuário; a mesma mensagem para qualquer falha (CA-LOGIN-02)."""

    error_messages = {
        "invalid_login": "Usuário ou senha inválidos.",
        "inactive": "Usuário ou senha inválidos.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "E-mail ou usuário"
        self.fields["username"].widget.attrs.update({"autofocus": True, "autocomplete": "username"})
        self.fields["password"].widget.attrs["autocomplete"] = "current-password"


# ---------------------------------------------------------------- US-30314
class PerfilForm(forms.Form):
    """Dados do perfil: nome, e-mail, telefone, cidade e disciplinas (CA-PERFIL-01/02)."""

    nome = forms.CharField(label="Nome", max_length=150, required=False)
    email = forms.EmailField(label="E-mail", max_length=150, required=False)
    telefone = forms.CharField(label="Telefone", max_length=20, required=False)
    cidade = forms.CharField(label="Cidade", max_length=100, required=False)
    disciplinas = forms.CharField(
        label="Disciplinas", max_length=200, required=False,
        help_text="Disciplinas que você leciona, separadas por vírgula.",
    )

    def __init__(self, *args, usuario, **kwargs):
        self.usuario = usuario
        self.professor = usuario.professor
        super().__init__(*args, **kwargs)
        _estilizar(self)
        if not self.is_bound:
            self.initial = {
                "nome": usuario.first_name,
                "email": usuario.email,
                "telefone": self.professor.telefone,
                "cidade": self.professor.cidade,
                "disciplinas": self.professor.disciplinas,
            }

    def clean_nome(self):
        return re.sub(r"\s+", " ", self.cleaned_data["nome"]).strip()

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if not email:
            if self.usuario.email:
                raise ValidationError("Informe um e-mail: ele é usado para entrar e recuperar a senha.")
            return email
        if email_em_uso(email, excluir_pk=self.usuario.pk):
            raise ValidationError(MSG_EMAIL_EM_USO_PERFIL)
        return email

    def salvar(self):
        usuario, professor = self.usuario, self.professor
        email_antigo = (usuario.email or "").lower()
        novo_email = self.cleaned_data["email"]

        usuario.first_name = self.cleaned_data["nome"][:150]
        # Contas criadas pelo cadastro usam o e-mail como nome de usuário; ao
        # trocar o e-mail, o nome de usuário acompanha para os dois não divergirem.
        if novo_email and novo_email != email_antigo and usuario.username.lower() == email_antigo:
            usuario.username = novo_email
        usuario.email = novo_email
        usuario.save()

        professor.telefone = self.cleaned_data["telefone"].strip()
        professor.cidade = self.cleaned_data["cidade"].strip()
        professor.disciplinas = self.cleaned_data["disciplinas"].strip()
        professor.save()


# ---------------------------------------------------------------- US-30319 / 30320
class PreferenciasForm(forms.ModelForm):
    """Valor-hora padrão, antecedência de cancelamento e dia de vencimento (CA-PREF-01/03).

    Os campos de número são declarados aqui (e não herdados do modelo) para que
    QUALQUER valor fora do intervalo — inclusive negativo — mostre a mensagem da
    especificação, e não a do campo genérico de inteiro positivo.
    """

    antecedencia_minima_cancelamento_horas = forms.IntegerField(
        label="Antecedência mínima para cancelar sem cobrança (horas)",
        min_value=0, max_value=720,
        error_messages={
            "required": "Informe a antecedência em horas (use 0 para não ter prazo).",
            "invalid": "Informe a antecedência em horas (use 0 para não ter prazo).",
            "min_value": "A antecedência deve estar entre 0 e 720 horas.",
            "max_value": "A antecedência deve estar entre 0 e 720 horas.",
        },
        widget=forms.NumberInput(attrs={"min": "0", "max": "720"}),
    )
    dia_vencimento_padrao = forms.IntegerField(
        label="Dia de vencimento das mensalidades",
        min_value=1, max_value=28,
        error_messages={
            "required": MSG_DIA_VENCIMENTO,
            "invalid": MSG_DIA_VENCIMENTO,
            "min_value": MSG_DIA_VENCIMENTO,
            "max_value": MSG_DIA_VENCIMENTO,
        },
        widget=forms.NumberInput(attrs={"min": "1", "max": "28"}),
    )

    class Meta:
        model = Professor
        fields = ["valor_hora_padrao", "antecedencia_minima_cancelamento_horas", "dia_vencimento_padrao"]
        labels = {"valor_hora_padrao": "Valor-hora padrão (R$)"}
        widgets = {"valor_hora_padrao": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)


# ---------------------------------------------------------------- US-30318
class SenhaAlterarForm(PasswordChangeForm):
    """Troca de senha pelo professor logado (CA-SENHA-01/02)."""

    error_messages = {
        **PasswordChangeForm.error_messages,
        "password_incorrect": "Senha atual incorreta.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)
        self.fields["old_password"].label = "Senha atual"
        self.fields["new_password1"].label = "Nova senha"
        self.fields["new_password2"].label = "Confirmar nova senha"
        self.fields["old_password"].widget.attrs.pop("autofocus", None)


# ---------------------------------------------------------------- US-30317
class SolicitarRedefinicaoForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)
        self.fields["email"].label = "E-mail"
