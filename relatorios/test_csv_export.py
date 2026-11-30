"""Exportação CSV: separador, BOM, vírgula decimal e proteção contra fórmulas."""
import csv
import io
from decimal import Decimal

import pytest

from relatorios.csv_export import celula, resposta_csv


@pytest.mark.parametrize("valor", ["=SOMA(A1)", "+1", "-1", "@usuario", "\tabc", "\rabc"])
def test_texto_que_parece_formula_recebe_apostrofo(valor):
    assert celula(valor) == "'" + valor


@pytest.mark.parametrize("valor, esperado", [
    ("Maria", "Maria"), ("1+1", "1+1"), (None, ""), (Decimal("1234.5"), "1234,50"), (Decimal("-3"), "-3,00"),
    (7, "7"), (0, "0"), (2.5, "2,50"), ("", ""),
])
def test_valores_comuns(valor, esperado):
    assert celula(valor) == esperado


def test_numero_negativo_nao_e_tratado_como_formula():
    assert celula(Decimal("-10.00")) == "-10,00"


def test_resposta_tem_bom_ponto_e_virgula_e_cabecalho_de_download():
    resposta = resposta_csv("x.csv", ["Nome", "Valor"], [["Ação", Decimal("5")], ["=cmd", 3]])

    assert resposta["Content-Type"] == "text/csv; charset=utf-8"
    assert resposta["Content-Disposition"] == 'attachment; filename="x.csv"'
    assert resposta.content.startswith(b"\xef\xbb\xbf")
    linhas = list(csv.reader(io.StringIO(resposta.content.decode("utf-8-sig")), delimiter=";"))
    assert linhas == [["Nome", "Valor"], ["Ação", "5,00"], ["'=cmd", "3"]]


def test_texto_com_ponto_e_virgula_e_aspas_continua_uma_celula():
    resposta = resposta_csv("x.csv", ["A"], [['diz "oi"; tchau']])

    linhas = list(csv.reader(io.StringIO(resposta.content.decode("utf-8-sig")), delimiter=";"))
    assert linhas[1] == ['diz "oi"; tchau']
