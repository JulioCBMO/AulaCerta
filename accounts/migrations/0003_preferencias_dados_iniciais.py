from django.db import migrations


def normalizar_preferencias(apps, schema_editor):
    """
    Prepara as linhas já existentes para as constraints da migration 0004:
    - valor-hora 0 (o antigo padrão) passa a ser "não informado" (NULL), como
      pede a US-30319;
    - dia de vencimento fora de 1..28 é ajustado para o limite mais próximo.
    """
    Professor = apps.get_model("accounts", "Professor")
    Professor.objects.filter(valor_hora_padrao__lte=0).update(valor_hora_padrao=None)
    Professor.objects.filter(dia_vencimento_padrao__lt=1).update(dia_vencimento_padrao=1)
    Professor.objects.filter(dia_vencimento_padrao__gt=28).update(dia_vencimento_padrao=28)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_perfil_e_preferencias"),
    ]

    operations = [
        migrations.RunPython(normalizar_preferencias, migrations.RunPython.noop),
    ]
