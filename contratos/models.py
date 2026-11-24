from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from alunos.models import Aluno

MSG_VALOR = "O valor deve ser maior que zero."
MSG_JA_VIGENTE = "O aluno já possui um contrato vigente."


class Contrato(models.Model):
    """
    Contrato de aulas do aluno (Proposta, item 4.3).

    US-30327 / CA-CON-01..03: criação; no máximo um contrato VIGENTE por aluno
    (garantido por um índice único parcial no banco), só para aluno ativo e com
    valor positivo.
    US-30330 / CA-CON-06..07: o valor mora nas vigências, para a renovação
    preservar o histórico.
    US-30331 / CA-CON-08..09: encerramento com data e motivo obrigatório.
    """

    class Modalidade(models.TextChoices):
        AVULSA = "AVULSA", "Aula avulsa"
        MENSALIDADE = "MENSALIDADE", "Mensalidade fixa"
        PACOTE = "PACOTE", "Pacote de horas"

    class Situacao(models.TextChoices):
        VIGENTE = "VIGENTE", "Vigente"
        ENCERRADO = "ENCERRADO", "Encerrado"

    aluno = models.ForeignKey(Aluno, on_delete=models.PROTECT, related_name="contratos")
    modalidade = models.CharField(max_length=12, choices=Modalidade.choices)
    carga_horaria_semanal = models.DecimalField(
        "carga horária semanal (horas)", max_digits=4, decimal_places=1,
        validators=[
            MinValueValidator(Decimal("0.1"), message="A carga horária deve ser maior que zero."),
            MaxValueValidator(Decimal("168"), message="A carga horária semanal não pode passar de 168 horas."),
        ],
    )
    data_inicio = models.DateField("início")
    data_fim = models.DateField("encerramento", null=True, blank=True)
    situacao = models.CharField(max_length=10, choices=Situacao.choices, default=Situacao.VIGENTE)
    motivo_encerramento = models.CharField(max_length=255, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data_inicio", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["aluno"], condition=models.Q(situacao="VIGENTE"),
                name="uniq_contrato_vigente_por_aluno",
            ),
            models.CheckConstraint(
                check=models.Q(carga_horaria_semanal__gt=0), name="contrato_carga_horaria_positiva",
            ),
            models.CheckConstraint(
                check=models.Q(data_fim__isnull=True) | models.Q(data_fim__gte=models.F("data_inicio")),
                name="contrato_fim_apos_inicio",
            ),
            models.CheckConstraint(
                check=models.Q(situacao="VIGENTE", data_fim__isnull=True)
                | models.Q(situacao="ENCERRADO", data_fim__isnull=False),
                name="contrato_situacao_coerente_com_fim",
            ),
        ]

    def __str__(self):
        return f"Contrato de {self.aluno} ({self.get_modalidade_display()})"

    @property
    def vigente(self):
        return self.situacao == self.Situacao.VIGENTE

    @property
    def vigencia_atual(self):
        """A vigência em aberto (sem data de fim); só existe enquanto o contrato é vigente."""
        return self.vigencias.filter(data_fim__isnull=True).first()

    @property
    def valor_atual(self):
        vigencia = self.vigencia_atual or self.vigencias.first()
        return vigencia.valor if vigencia else None


class ContratoVigencia(models.Model):
    """Um período do contrato com um valor. A renovação fecha a anterior e abre a nova."""

    contrato = models.ForeignKey(Contrato, on_delete=models.CASCADE, related_name="vigencias")
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    data_inicio = models.DateField("início")
    data_fim = models.DateField("fim", null=True, blank=True)

    class Meta:
        ordering = ["-data_inicio"]
        verbose_name = "vigência"
        constraints = [
            models.UniqueConstraint(fields=["contrato", "data_inicio"], name="uniq_vigencia_por_inicio"),
            models.UniqueConstraint(
                fields=["contrato"], condition=models.Q(data_fim__isnull=True),
                name="uniq_vigencia_aberta_por_contrato",
            ),
            models.CheckConstraint(check=models.Q(valor__gt=0), name="vigencia_valor_positivo"),
            models.CheckConstraint(
                check=models.Q(data_fim__isnull=True) | models.Q(data_fim__gte=models.F("data_inicio")),
                name="vigencia_fim_apos_inicio",
            ),
        ]

    def __str__(self):
        return f"R$ {self.valor} desde {self.data_inicio:%d/%m/%Y}"
