"""Testes da busca por código de barras (sem internet: a rede é trocada por uma versão falsa)."""

import pytest

from app import banco, produtos


@pytest.fixture(autouse=True)
def banco_temporario(tmp_path, monkeypatch):
    monkeypatch.setenv("CLICA_DB", str(tmp_path / "teste.db"))
    banco.iniciar()


def test_gtin_valido():
    assert produtos.gtin_valido("4006381333931")           # EAN-13 de verdade
    assert not produtos.gtin_valido("4006381333932")       # dígito verificador errado
    assert not produtos.gtin_valido("123")                 # tamanho errado
    assert produtos.gtin_valido("4006-3813 33931")         # traços e espaços são ignorados


@pytest.mark.parametrize("texto, esperado", [
    ("3 L", (3.0, "L", 1)),
    ("500g", (500.0, "g", 1)),
    ("1,5 kg", (1.5, "kg", 1)),
    ("2 x 200 g", (200.0, "g", 2)),
    ("Sabão líquido OMO 3L", (3.0, "L", 1)),
    ("75 cl", (750.0, "ml", 1)),
    ("12 unidades", (12.0, "un", 1)),
    ("3 Lavagens", None),
    ("sem medida", None),
    ("", None),
])
def test_ler_quantidade(texto, esperado):
    assert produtos.ler_quantidade(texto) == esperado


def resposta_off(url, headers=None, timeout=4.0):
    assert "openfoodfacts" in url
    return {"status": 1, "product": {"product_name": "Sabão líquido", "brands": "OMO,Unilever", "quantity": "3 L"}}


def test_cascata_open_food_facts(monkeypatch):
    monkeypatch.setattr(produtos, "http_json", resposta_off)
    achado = produtos.buscar_produto("4006381333931")
    assert (achado.nome, achado.quantidade, achado.unidade, achado.fonte) == ("OMO Sabão líquido", 3.0, "L", "Open Food Facts")


def test_meu_banco_vem_primeiro_e_nao_usa_internet(monkeypatch):
    banco.salvar_produto("4006381333931", "Becker 5 L", 5, "L")

    def nao_pode_chamar(*a, **k):
        raise AssertionError("não devia ir para a internet")

    monkeypatch.setattr(produtos, "http_json", nao_pode_chamar)
    achado = produtos.buscar_produto("4006381333931")
    assert (achado.nome, achado.fonte) == ("Becker 5 L", "meu banco")


def test_sem_resultado_em_lugar_nenhum(monkeypatch):
    monkeypatch.setattr(produtos, "http_json", lambda *a, **k: None)
    monkeypatch.delenv("COSMOS_TOKEN", raising=False)
    assert produtos.buscar_produto("4006381333931") is None
