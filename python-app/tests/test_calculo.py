"""Testes do cálculo. Rodar:  pytest tests/ -v"""

import importlib.util
import random
import sys
from pathlib import Path

import pytest

from app.calculo import Oferta, aplicar_promocao, calcular, comparar, pct_mais_caro
from app.formatacao import dinheiro, fmt_num, ler_numero
from app.textos import texto_para_copiar


# ---------- formatação ----------

def test_ler_numero():
    assert ler_numero("33,90") == 33.9
    assert ler_numero("1.234,50") == 1234.5
    assert ler_numero("1.500") == 1500
    assert ler_numero("7.5") == 7.5
    assert ler_numero("") is None
    assert ler_numero("abc") is None


def test_dinheiro_e_numero():
    assert dinheiro(1234.5) == "R$ 1.234,50"
    assert dinheiro(0.33167) == "R$ 0,332"          # abaixo de R$ 1 mostra 3 casas
    assert dinheiro(0.5) == "R$ 0,500"
    assert fmt_num(5) == "5"
    assert fmt_num(0.75) == "0,75"


# ---------- promoções ----------

def test_leve_3_pague_2():
    fator, cash, texto, erro = aplicar_promocao(Oferta(9.0, 1, "L", promo="lp", leve=3, pague=2))
    assert round(9.0 * fator, 2) == 6.00 and not erro and texto == "Leve 3, pague 2"


def test_segunda_unidade_desconto_extra_e_cashback():
    assert round(10 * aplicar_promocao(Oferta(10, 1, "L", promo="seg", seg=40))[0], 2) == 8.00
    assert round(10 * aplicar_promocao(Oferta(10, 1, "L", desc=10))[0], 2) == 9.00
    r = calcular([Oferta(10, 1, "L", cash=3)])[0]
    assert round(r.efetivo, 2) == 7.00


def test_promocao_invalida_e_ignorada():
    r = calcular([Oferta(10, 1, "L", promo="lp", leve=2, pague=3)])[0]
    assert r.efetivo == 10 and r.erro_promo and not r.promo_texto


# ---------- comparação ----------

def sabao(usos_omo=None, usos_becker=None):
    return [
        Oferta(19.90, 3, "L", nome="OMO", loja="Pão de Açúcar", usos=usos_omo),
        Oferta(29.90, 5, "L", nome="Becker", loja="Mercado do bairro", usos=usos_becker),
    ]


def test_exemplo_do_sabao_por_litro():
    (g,) = comparar(calcular(sabao()), "lavagem")
    melhor, outro = g.ranking
    assert melhor.oferta.nome == "Becker"
    assert dinheiro(melhor.ref) == "R$ 5,98"
    assert dinheiro(outro.ref) == "R$ 6,63"
    assert pct_mais_caro(outro, melhor) == 11
    assert not g.empate and not g.flagra          # a maior é a melhor: não é flagra


def test_exemplo_do_sabao_por_lavagem():
    (g,) = comparar(calcular(sabao(60, 50)), "lavagem")
    melhor, outro = g.ranking
    assert g.modo == "uso" and melhor.oferta.nome == "OMO"
    assert dinheiro(melhor.ref) == "R$ 0,332"
    assert dinheiro(outro.ref) == "R$ 0,598"
    assert pct_mais_caro(outro, melhor) == 80


def test_usos_so_de_uma_oferta_nao_compara_por_uso():
    (g,) = comparar(calcular(sabao(60, None)), "lavagem")
    assert g.modo == "base" and g.avisos == ["Põe os usos de todas as ofertas pra comparar por lavagem."]


def test_flagra_quando_a_maior_embalagem_nao_compensa():
    ofertas = [Oferta(19.90, 3, "L"), Oferta(40.00, 5, "L")]    # 6,63/L contra 8,00/L
    (g,) = comparar(calcular(ofertas))
    assert g.flagra and g.ranking[0].total == 3


def test_empate_abaixo_de_meio_por_cento():
    (g,) = comparar(calcular([Oferta(10, 1, "L"), Oferta(10.04, 1, "L")]))
    assert g.empate and not g.flagra


def test_tipos_diferentes_nao_se_misturam():
    ofertas = [Oferta(10, 1, "kg"), Oferta(9, 900, "g"), Oferta(5, 1, "L"), Oferta(9, 2, "L")]
    grupos = comparar(calcular(ofertas))
    assert [g.tipo for g in grupos] == ["massa", "volume"]


def test_uma_oferta_so_nao_compara():
    assert comparar(calcular([Oferta(10, 1, "L"), Oferta(0, 1, "L")])) == []


def test_texto_para_copiar():
    grupos = comparar(calcular(sabao()), "lavagem")
    linhas = texto_para_copiar(grupos, "Sabão líquido").splitlines()
    assert linhas[0] == "Clica e Compara: Sabão líquido"
    assert linhas[1] == "Melhor compra: Becker, 5 L (Mercado do bairro), a R$ 5,98/L"
    assert linhas[2] == "OMO, 3 L (Pão de Açúcar): R$ 6,63/L, 11% mais caro"
    assert linhas[-1] == "Compara só o preço, não a qualidade."


# ---------- equivale ao Python de estudo de uma pasta só? ----------

ANTIGO = Path(__file__).resolve().parents[2] / "python" / "comparador_ofertas.py"


@pytest.mark.skipif(not ANTIGO.exists(), reason="python/comparador_ofertas.py não está no repositório")
def test_resultado_igual_ao_comparador_de_um_arquivo_so():
    """300 comparações aleatórias: o texto pra colar tem que sair idêntico nas duas versões."""
    spec = importlib.util.spec_from_file_location("antigo", ANTIGO)
    antigo = importlib.util.module_from_spec(spec)
    sys.modules["antigo"] = antigo            # os dataclasses precisam achar o módulo pelo nome
    spec.loader.exec_module(antigo)

    azar = random.Random(42)
    for _ in range(300):
        tipo = azar.choice([("g", "kg"), ("ml", "L"), ("un",)])
        dados = []
        for _ in range(azar.randint(2, 4)):
            d = dict(
                preco=round(azar.uniform(1, 80), 2),
                quantidade=azar.choice([1, 2, 3, 5, 12, 250, 500, 900, 1000]),
                unidade=azar.choice(tipo),
                nome=azar.choice(["", "A", "B"]),
                loja=azar.choice(["", "X"]),
                itens=azar.choice([1, 1, 1, 6]),
                usos=azar.choice([None, None, 20, 60]),
            )
            if azar.random() < 0.3:
                d.update(promo="lp", leve=3, pague=2)
            elif azar.random() < 0.2:
                d.update(promo="seg", seg=azar.choice([30, 40, 50]))
            if azar.random() < 0.2:
                d["desc"] = 10
            if azar.random() < 0.2:
                d["cash"] = 0.5
            dados.append(d)
        novo = texto_para_copiar(comparar(calcular([Oferta(**d) for d in dados]), "lavagem"), "Teste")
        velho = antigo.texto_para_copiar(antigo.comparar(antigo.calcular([antigo.Oferta(**d) for d in dados]), "lavagem"), "Teste")
        assert novo == velho
