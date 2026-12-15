from ocr import validar_dados
import pytest


@pytest.fixture
def dados_cartucho():
    return {
        "lote": "L5R6833",
        "fabricacao": "F0826",
        "validade": "V0828"
    }

def test_cartucho_valido(dados_cartucho):
  resultado = validar_dados(
    dados_cartucho,
    "L5R6833",
    "F0826",
    "V0828"
  )

  assert resultado["aprovado"] is True
  assert resultado["motivos"] == []


@pytest.mark.parametrize("lote, motivo", [
    ("L5R6834", "lote divergente do lote-mãe"),
    ("L5P6833", "lote divergente do lote-mãe"),
    ("L5R6838", "lote divergente do lote-mãe"),
    ("", "lote divergente do lote-mãe"),
    (None, "lote não identificado pelo OCR")
])
def test_lote_divergente(dados_cartucho, lote, motivo):
    dados_cartucho["lote"] = lote
    resultado = validar_dados(
        dados_cartucho,
        "L5R6833",
        "F0826",
        "V0828"
    )

    assert resultado["aprovado"] is False
    assert motivo in resultado["motivos"]