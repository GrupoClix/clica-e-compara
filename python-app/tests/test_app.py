"""Testes do site inteiro (rotas, formulário, banco, API) usando o cliente de teste do FastAPI."""

import pytest
from fastapi.testclient import TestClient

from app import produtos
from app.main import app

GTIN = "4006381333931"


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("CLICA_DB", str(tmp_path / "teste.db"))
    monkeypatch.setattr(produtos, "http_json", lambda *a, **k: None)      # sem internet nos testes
    with TestClient(app) as c:            # o "with" roda a criação das tabelas
        yield c


def formulario(n=2, **extra):
    dados = {
        "n": str(n), "produto": "Sabão líquido", "nome_uso": "lavagem",
        "nome_0": "OMO", "loja_0": "Pão de Açúcar", "preco_0": "19,90", "qtd_0": "3", "un_0": "L",
        "nome_1": "Becker", "loja_1": "Mercado do bairro", "preco_1": "29,90", "qtd_1": "5", "un_1": "L",
        "acao": "comparar",
    }
    dados.update(extra)
    return dados


def test_pagina_inicial(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "Clica e Compara" in r.text and "Oferta B" in r.text


def test_exemplo_ja_calcula(cliente):
    r = cliente.get("/?exemplo=1")
    assert "Melhor compra" in r.text and "R$ 5,98" in r.text and "Becker, 5 L" in r.text and "11% mais caro" in r.text


def test_comparar_pelo_formulario(cliente):
    r = cliente.post("/", data=formulario())
    assert "Melhor compra" in r.text and "R$ 5,98" in r.text
    assert "Clica e Compara: Sabão líquido" in r.text            # texto pra copiar


def test_comparar_por_uso(cliente):
    r = cliente.post("/", data=formulario(usos_0="60", usos_1="50"))
    assert "R$ 0,332" in r.text and "80% mais caro" in r.text


def test_promocao_invalida_mostra_aviso(cliente):
    r = cliente.post("/", data=formulario(leve_0="2", pague_0="3"))
    assert "leve precisa ser maior que pague" in r.text


def test_adiciona_e_tira_oferta(cliente):
    r = cliente.post("/", data=formulario(acao="add"))
    assert "Oferta C" in r.text and 'name="n" value="3"' in r.text
    r = cliente.post("/", data=formulario(n=3, acao="del:2"))
    assert "Oferta C" not in r.text


def test_limpa_tudo(cliente):
    r = cliente.post("/", data=formulario(acao="limpar"))
    assert 'value="OMO"' not in r.text and "Preenche o preço" in r.text


def test_atalho_de_categoria_troca_o_produto_e_mantem_as_ofertas(cliente):
    r = cliente.post("/", data=formulario(acao="atalho:papel"))
    assert 'value="Papel higiênico"' in r.text and 'value="folha"' in r.text
    assert 'value="OMO"' in r.text                                   # as ofertas continuam
    assert 'aria-pressed="true"' in r.text                           # o atalho fica marcado


def test_atalho_desconhecido_nao_quebra(cliente):
    r = cliente.post("/", data=formulario(acao="atalho:xyz"))
    assert r.status_code == 200 and 'value="Sabão líquido"' in r.text


def test_barra_de_acao_resume_o_melhor(cliente):
    r = cliente.get("/?exemplo=1")
    assert "barra-cta" in r.text and "R$ 5,98/L" in r.text
    assert "Preenche 2 ofertas" in cliente.get("/").text


def test_busca_por_codigo_de_barras(cliente, monkeypatch):
    monkeypatch.setattr(produtos, "http_json", lambda *a, **k: {
        "status": 1, "product": {"product_name": "Sabão líquido", "brands": "OMO", "quantity": "3 L"}})
    r = cliente.post("/", data={"n": "2", "acao": "buscar:0", "gtin_0": GTIN, "un_0": "g", "un_1": "g"})
    assert "Achei: OMO Sabão líquido" in r.text and 'value="OMO Sabão líquido"' in r.text
    assert 'name="qtd_0" value="3"' in r.text


def test_codigo_invalido_e_nao_encontrado(cliente):
    r = cliente.post("/", data={"n": "2", "acao": "buscar:0", "gtin_0": "123"})
    assert "não parece válido" in r.text
    r = cliente.post("/", data={"n": "2", "acao": "buscar:0", "gtin_0": GTIN})
    assert "Não achei esse código" in r.text


def test_salvar_historico_produtos_e_csv(cliente):
    dados = formulario(acao="salvar", gtin_0=GTIN)
    r = cliente.post("/", data=dados)
    assert "Consulta salva" in r.text

    assert "Sabão líquido" in cliente.get("/historico").text
    lista = cliente.get("/produtos")
    assert "OMO" in lista.text and "R$ 6,63/L" in lista.text
    detalhe = cliente.get(f"/produto/{GTIN}")
    assert detalhe.status_code == 200 and "Pão de Açúcar" in detalhe.text

    csv = cliente.get("/exportar.csv")
    assert csv.status_code == 200 and "codigo_de_barras" in csv.text and GTIN in csv.text and ";" in csv.text

    # a segunda leitura do mesmo código já vem do meu banco, sem internet
    r = cliente.post("/", data={"n": "2", "acao": "buscar:0", "gtin_0": GTIN})
    assert "fonte: meu banco" in r.text


def test_salvar_sem_comparacao_avisa(cliente):
    r = cliente.post("/", data={"n": "2", "acao": "salvar"})
    assert "Preenche pelo menos duas ofertas" in r.text


def test_apagar_consulta(cliente):
    cliente.post("/", data=formulario(acao="salvar"))
    r = cliente.post("/historico/1/apagar", follow_redirects=False)
    assert r.status_code == 303
    assert "Nada salvo ainda" in cliente.get("/historico").text


def test_produto_inexistente_da_404(cliente):
    assert cliente.get("/produto/000").status_code == 404


def test_api_comparar(cliente):
    corpo = {"produto": "Sabão líquido", "nome_uso": "lavagem", "ofertas": [
        {"preco": 19.9, "quantidade": 3, "unidade": "L", "nome": "OMO"},
        {"preco": 29.9, "quantidade": 5, "unidade": "L", "nome": "Becker", "usos": None},
    ]}
    r = cliente.post("/api/comparar", json=corpo)
    assert r.status_code == 200
    g = r.json()["grupos"][0]
    assert g["nome"] == "Becker, 5 L" and g["preco"] == "R$ 5,98" and g["outros"][0]["pct"] == 11


def test_api_comparar_valida_a_entrada(cliente):
    assert cliente.post("/api/comparar", json={"ofertas": [{"preco": 1, "quantidade": 1}]}).status_code == 422
    ruim = {"ofertas": [{"preco": -1, "quantidade": 1}, {"preco": 1, "quantidade": 1}]}
    assert cliente.post("/api/comparar", json=ruim).status_code == 422


def test_api_produto(cliente, monkeypatch):
    assert cliente.get("/api/produto/123").status_code == 422
    assert cliente.get(f"/api/produto/{GTIN}").status_code == 404
    monkeypatch.setattr(produtos, "http_json", lambda *a, **k: {
        "status": 1, "product": {"product_name": "Café", "brands": "", "quantity": "500 g"}})
    r = cliente.get(f"/api/produto/{GTIN}")
    assert r.json()["nome"] == "Café" and r.json()["quantidade"] == 500.0
