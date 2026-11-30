"""Exportação CSV: separador `;` e BOM UTF-8 (o Excel em português abre direto, com acentos e vírgula decimal)."""
import csv
from decimal import Decimal

from django.http import HttpResponse

PREFIXOS_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def celula(valor):
    """
    Texto vira texto seguro: começar com = + - @ faria o Excel executá-lo como fórmula
    (injeção de CSV), então recebe um apóstrofo na frente. Números saem com vírgula decimal.
    """
    if valor is None:
        return ""
    if isinstance(valor, (Decimal, float)):
        return f"{valor:.2f}".replace(".", ",")
    if isinstance(valor, int):
        return str(valor)
    texto = str(valor)
    if texto.startswith(PREFIXOS_DE_FORMULA):
        return "'" + texto
    return texto


def resposta_csv(nome_arquivo, cabecalho, linhas):
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = f'attachment; filename="{nome_arquivo}"'
    resposta.write("\ufeff")
    escritor = csv.writer(resposta, delimiter=";", lineterminator="\r\n")
    escritor.writerow([celula(c) for c in cabecalho])
    for linha in linhas:
        escritor.writerow([celula(c) for c in linha])
    return resposta
