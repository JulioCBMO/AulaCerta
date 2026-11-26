from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

MSG_DIA_VENCIMENTO = "O dia de vencimento deve estar entre 1 e 28."


class Professor(models.Model):
    """
    Extensão do usuário padrão do Django (contrib.auth.User) com o perfil e as
    preferências do professor (Proposta, item 4.1).

    US-30314 / CA-PERFIL-01: telefone, cidade e disciplinas.
    US-30319 / CA-PREF-01:   valores iniciais ao criar a conta — antecedência de
                             24 horas, vencimento no dia 10 e valor-hora não
                             informado (NULL, e não zero).
    US-30320 / CA-PREF-03:   o dia de vencimento fica entre 1 e 28, para existir
                             em todos os meses.
    Toda entidade de aluno/agenda/financeiro continua vinculada ao usuário, o que
    garante o isolamento de dados entre professores.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="professor",
    )

    # Perfil (US-30314)
    telefone = models.CharField(max_length=20, blank=True)
    cidade = models.CharField(max_length=100, blank=True)
    disciplinas = models.CharField(
        max_length=200, blank=True,
        help_text="Disciplinas que você leciona, separadas por vírgula.",
    )

    # Preferências (US-30319 / US-30320)
    valor_hora_padrao = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True, default=None,
        validators=[MinValueValidator(Decimal("0.01"), message="O valor-hora deve ser maior que zero.")],
        help_text="Valor padrão da hora-aula, usado quando o aluno não tem valor próprio definido.",
    )
    antecedencia_minima_cancelamento_horas = models.PositiveIntegerField(
        default=24,
        validators=[MaxValueValidator(720, message="A antecedência deve ser de no máximo 720 horas (30 dias).")],
        help_text="Antecedência mínima (em horas) para cancelar uma aula sem cobrança.",
    )
    dia_vencimento_padrao = models.PositiveSmallIntegerField(
        default=10,
        validators=[
            MinValueValidator(1, message=MSG_DIA_VENCIMENTO),
            MaxValueValidator(28, message=MSG_DIA_VENCIMENTO),
        ],
        help_text="Dia do mês sugerido como vencimento das mensalidades (1 a 28).",
    )

    class Meta:
        verbose_name = "professor"
        verbose_name_plural = "professores"
        constraints = [
            models.CheckConstraint(
                check=models.Q(valor_hora_padrao__isnull=True) | models.Q(valor_hora_padrao__gt=0),
                name="professor_valor_hora_nulo_ou_positivo",
            ),
            models.CheckConstraint(
                check=models.Q(dia_vencimento_padrao__gte=1, dia_vencimento_padrao__lte=28),
                name="professor_dia_vencimento_1_a_28",
            ),
        ]

    def __str__(self):
        return f"Professor: {self.user.get_username()}"

    @classmethod
    def do_usuario(cls, usuario):
        """As preferências do usuário, criando a linha se uma conta antiga ainda não tiver."""
        professor, _ = cls.objects.get_or_create(user=usuario)
        return professor

    @property
    def nome_exibicao(self):
        return self.user.get_full_name() or self.user.get_username()
