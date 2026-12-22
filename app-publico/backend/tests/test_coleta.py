import json
import os
import sys

import pytest

os.environ["TABELA"] = "t"
os.environ["ORIGEM_SEGREDO"] = "segredo-de-teste-bem-longo-123"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "coleta"))
import app  # noqa: E402


class Tab:
    def __init__(self, erro=None):
        self.itens, self.erro = [], erro

    def put_item(self, Item):
        if self.erro:
            raise self.erro
        self.itens.append(Item)


class Limite(Exception):
    response = {"Error": {"Code": "ProvisionedThroughputExceededException"}}


@pytest.fixture
def tab(monkeypatch):
    t = Tab()
    monkeypatch.setattr(app, "_tabela", t)
    return t


def corpo(**mud):
    d = {"v": 1, "consent": True, "cid": "a1b2c3d4-e5f6-7890", "categoria": "agua", "produto": "Água",
         "uso": "", "ofertas": [{"marca": "A", "loja": "X", "preco": 5.98, "qtd": 1, "un": "L", "itens": 1,
                                 "usos": 0, "promo": ""}],
         "grupos": [{"tipo": "volume", "modo": "padrao", "empate": False, "flagra": False,
                     "ordem": [{"marca": "A", "loja": "X", "ref": 5.98}]}]}
    d.update(mud)
    return d


def ev(d, segredo="segredo-de-teste-bem-longo-123", metodo="POST", bruto=None):
    return {"headers": {"X-Origin-Verify": segredo, "content-type": "application/json"},
            "requestContext": {"http": {"method": metodo}},
            "body": bruto if bruto is not None else json.dumps(d), "isBase64Encoded": False}


def test_grava_com_consentimento(tab):
    r = app.handler(ev(corpo()))
    assert r["statusCode"] == 204 and len(tab.itens) == 1
    it = tab.itens[0]
    assert it["pk"].count("-") == 2 and "#" in it["sk"] and it["ttl"] > 0
    assert set(it) >= {"cid", "ofertas", "grupos", "categoria"}


def test_nao_guarda_ip_nem_cabecalhos(tab):
    e = ev(corpo())
    e["headers"]["x-forwarded-for"] = "200.1.2.3"
    e["requestContext"]["http"]["sourceIp"] = "200.1.2.3"
    app.handler(e)
    assert "200.1.2.3" not in json.dumps(tab.itens, default=str)


@pytest.mark.parametrize("c", [False, None, "true", 1])
def test_recusa_sem_consentimento(tab, c):
    assert app.handler(ev(corpo(consent=c)))["statusCode"] == 400 and not tab.itens


def test_recusa_sem_segredo(tab):
    assert app.handler(ev(corpo(), segredo="errado"))["statusCode"] == 403
    e = ev(corpo()); e["headers"].pop("X-Origin-Verify")
    assert app.handler(e)["statusCode"] == 403 and not tab.itens


def test_so_post(tab):
    assert app.handler(ev(corpo(), metodo="GET"))["statusCode"] == 405


def test_limite_de_tamanho(tab):
    assert app.handler(ev(None, bruto="x" * 9000))["statusCode"] == 413


@pytest.mark.parametrize("bruto", ["{", "[]", "null", '"a"'])
def test_json_invalido(tab, bruto):
    assert app.handler(ev(None, bruto=bruto))["statusCode"] == 400


@pytest.mark.parametrize("mud", [
    {"cid": "curto"}, {"cid": "a" * 100}, {"cid": "<script>alert(1)</script>"}, {"ofertas": []},
    {"ofertas": [{"preco": "5"}]}, {"ofertas": [{"preco": -1, "qtd": 1}]},
    {"ofertas": [{"preco": 1e12, "qtd": 1}]}, {"grupos": "x"}, {"ofertas": ["a"]},
])
def test_valida_esquema(tab, mud):
    assert app.handler(ev(corpo(**mud)))["statusCode"] == 400 and not tab.itens


def test_trunca_e_limpa_texto(tab):
    d = corpo(produto="A\u0000" + "b" * 500 + "\n\n")
    d["ofertas"][0]["un"] = "xx"
    assert app.handler(ev(d))["statusCode"] == 204
    it = tab.itens[0]
    assert len(it["produto"]) <= 80 and "\x00" not in it["produto"]
    assert it["ofertas"][0]["un"] == "outra"


def test_ignora_campos_extras(tab):
    d = corpo(ip="1.2.3.4", email="a@b.com")
    app.handler(ev(d))
    assert "ip" not in tab.itens[0] and "email" not in tab.itens[0]


def test_limite_de_escrita_devolve_429(monkeypatch):
    monkeypatch.setattr(app, "_tabela", Tab(Limite()))
    assert app.handler(ev(corpo()))["statusCode"] == 429


def test_falha_generica_devolve_500(monkeypatch):
    monkeypatch.setattr(app, "_tabela", Tab(RuntimeError("detalhe interno")))
    r = app.handler(ev(corpo()))
    assert r["statusCode"] == 500 and "detalhe" not in json.dumps(r)


def test_base64(tab):
    import base64
    e = ev(None)
    e["body"] = base64.b64encode(json.dumps(corpo()).encode()).decode(); e["isBase64Encoded"] = True
    assert app.handler(e)["statusCode"] == 204
