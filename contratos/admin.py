from django.contrib import admin

from .models import Contrato, ContratoVigencia


class VigenciaInline(admin.TabularInline):
    model = ContratoVigencia
    extra = 0


@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    list_display = ("aluno", "modalidade", "situacao", "data_inicio", "data_fim")
    list_filter = ("situacao", "modalidade")
    search_fields = ("aluno__nome",)
    inlines = [VigenciaInline]
