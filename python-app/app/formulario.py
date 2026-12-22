"""Ponte entre o formulário HTML (texto) e o cálculo (números).

O navegador manda tudo como texto: "19,90", "3", "L". Aqui a gente:
    - guarda o texto cru de cada campo (para devolver o formulário como a pessoa deixou);
    - converte esse texto em objetos Oferta quando for hora de calcular.

Os campos de cada oferta têm o número dela no nome: preco_0, preco_1, qtd_0, qtd_1...
"""

from __future__ import annotations

from typing import Any

from .calculo import MAX_OFERTAS, UNIDADES, Oferta, tipo_de_promo
from .formatacao import ler_numero

CAMPOS = ("nome", "loja", "gtin", "preco", "qtd", "un", "itens", "usos", "leve", "pague", "seg", "desc", "cash")


# Atalhos de categoria: tocar preenche o produto e como medir o uso, sem apagar as ofertas.
ATALHOS = [
    {"chave": "sabao",  "rotulo": "Sabão",  "produto": "Sabão líquido",   "uso": "lavagem", "icone": "c-sabao"},
    {"chave": "papel",  "rotulo": "Papel",  "produto": "Papel higiênico", "uso": "folha",   "icone": "c-papel"},
    {"chave": "fralda", "rotulo": "Fralda", "produto": "Fralda",          "uso": "",        "icone": "c-fralda"},
    {"chave": "cafe",   "rotulo": "Café",   "produto": "Café",            "uso": "xícara",  "icone": "c-cafe"},
    {"chave": "arroz",  "rotulo": "Arroz",  "produto": "Arroz",           "uso": "porção",  "icone": "c-arroz"},
    {"chave": "leite",  "rotulo": "Leite",  "produto": "Leite",           "uso": "",        "icone": "c-leite"},
]


def vazio() -> dict[str, str]:
    campos = {c: "" for c in CAMPOS}
    campos["un"] = "g"
    return campos


def exemplo() -> tuple[list[dict[str, str]], str, str]:
    """O exemplo do sabão: OMO 3 L a R$ 19,90 x Becker 5 L a R$ 29,90."""
    omo = {**vazio(), "nome": "OMO", "loja": "Pão de Açúcar", "preco": "19,90", "qtd": "3", "un": "L"}
    becker = {**vazio(), "nome": "Becker", "loja": "Mercado do bairro", "preco": "29,90", "qtd": "5", "un": "L"}
    return [omo, becker], "Sabão líquido", "lavagem"


def ler_campos(form: Any) -> list[dict[str, str]]:
    """Lê do formulário o texto de cada campo de cada oferta."""
    try:
        quantas = int(form.get("n", 2))
    except (TypeError, ValueError):
        quantas = 2
    quantas = max(2, min(MAX_OFERTAS, quantas))
    base = vazio()
    return [
        {c: str(form.get(f"{c}_{i}", base[c])).strip()[:80] for c in CAMPOS}
        for i in range(quantas)
    ]


def _inteiro(texto: str):
    numero = ler_numero(texto)
    return int(numero) if numero is not None else None


def para_oferta(c: dict[str, str]) -> Oferta:
    """Converte o texto de uma oferta em número. Campo vazio ou ruim vira 0 (oferta inválida)."""
    itens = _inteiro(c["itens"])
    leve, pague, seg = _inteiro(c["leve"]), _inteiro(c["pague"]), ler_numero(c["seg"])
    return Oferta(
        preco=ler_numero(c["preco"]) or 0.0,
        quantidade=ler_numero(c["qtd"]) or 0.0,
        unidade=c["un"] if c["un"] in UNIDADES else "g",
        nome=c["nome"],
        loja=c["loja"],
        gtin=c["gtin"],
        itens=itens if itens and itens >= 1 else 1,
        usos=ler_numero(c["usos"]),
        promo=tipo_de_promo(leve, pague, seg),
        leve=leve,
        pague=pague,
        seg=seg,
        desc=ler_numero(c["desc"]),
        cash=ler_numero(c["cash"]),
    )
