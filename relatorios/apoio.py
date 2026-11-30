"""Auxiliares dos testes dos relatórios."""
import csv
import io


def linhas_csv(resposta):
    """O CSV da resposta como lista de linhas (já sem o BOM)."""
    return list(csv.reader(io.StringIO(resposta.content.decode("utf-8-sig")), delimiter=";"))
