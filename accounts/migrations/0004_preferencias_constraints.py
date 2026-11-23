from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_preferencias_dados_iniciais"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="professor",
            constraint=models.CheckConstraint(
                check=models.Q(("valor_hora_padrao__isnull", True), ("valor_hora_padrao__gt", 0), _connector="OR"),
                name="professor_valor_hora_nulo_ou_positivo",
            ),
        ),
        migrations.AddConstraint(
            model_name="professor",
            constraint=models.CheckConstraint(
                check=models.Q(("dia_vencimento_padrao__gte", 1), ("dia_vencimento_padrao__lte", 28)),
                name="professor_dia_vencimento_1_a_28",
            ),
        ),
    ]
