from django.contrib.auth.password_validation import NumericPasswordValidator


class SenhaNaoSoNumerica(NumericPasswordValidator):
    """CA-CONTA-02: mesma regra do validador padrão, com a mensagem pedida na US-30313."""

    def validate(self, password, user=None):
        if password.isdigit():
            from django.core.exceptions import ValidationError

            raise ValidationError(self.get_help_text(), code="password_entirely_numeric")

    def get_help_text(self):
        return "A senha não pode ser só numérica."
