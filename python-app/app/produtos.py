"""Descobre o produto a partir do código de barras (GTIN/EAN).

A busca é em cascata, do mais barato e confiável para o mais distante:
    1. Meu banco       produtos que já cadastrei (instantâneo, funciona offline)
    2. Open Food Facts base aberta e gratuita, boa para alimentos
    3. Cosmos          base brasileira; só roda se a variável COSMOS_TOKEN existir
    4. Nada            a pessoa preenche uma vez e o app lembra na próxima

Cada passo que falha (sem internet, produto desconhecido) simplesmente passa para o próximo.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass
from typing import Optional

from . import banco

USER_AGENT = "ClicaECompara/0.1 (projeto de estudo; Grupo Clix)"


@dataclass
class ProdutoEncontrado:
    gtin: str
    nome: str
    quantidade: Optional[float] = None
    unidade: str = ""
    itens: int = 1
    fonte: str = ""          # "meu banco", "Open Food Facts" ou "Cosmos"


# ----------------------------------------------------------------------------
# Código de barras
# ----------------------------------------------------------------------------


def normalizar_gtin(texto: str) -> str:
    """Deixa só os números: '7891-0000 100' vira '78910000100' (sem espaços nem traços)."""
    return re.sub(r"\D", "", texto or "")


def gtin_valido(codigo: str) -> bool:
    """Confere o tamanho (8, 12, 13 ou 14) e o dígito verificador.

    Regra: da direita para a esquerda, ignorando o último dígito, multiplica por 3, 1, 3, 1...
    Soma tudo. O dígito verificador é o que falta para chegar na próxima dezena.
    """
    codigo = normalizar_gtin(codigo)
    if len(codigo) not in (8, 12, 13, 14):
        return False
    corpo, verificador = codigo[:-1], int(codigo[-1])
    soma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(corpo)))
    return (10 - soma % 10) % 10 == verificador


# ----------------------------------------------------------------------------
# "500 g", "1,5 kg", "2 x 200 g", "3L": lê a quantidade que vem escrita no produto
# ----------------------------------------------------------------------------

_UNIDADES_TEXTO = {
    "kg": ("kg", 1), "g": ("g", 1),
    "ml": ("ml", 1), "cl": ("ml", 10),
    "l": ("L", 1), "lt": ("L", 1), "litro": ("L", 1), "litros": ("L", 1),
    "un": ("un", 1), "und": ("un", 1), "unid": ("un", 1), "unidade": ("un", 1), "unidades": ("un", 1),
}
_PADRAO_QTD = re.compile(
    r"(?:(\d+)\s*[x×]\s*)?(\d+(?:[.,]\d+)?)\s*(kg|g|ml|cl|litros?|lt|l|unidades?|unid|und|un)(?![a-zà-ú])",
    re.IGNORECASE,
)


def ler_quantidade(texto: str) -> Optional[tuple[float, str, int]]:
    """Devolve (quantidade, unidade, itens) ou None. Ex.: '2 x 200 g' -> (200.0, 'g', 2)."""
    achou = _PADRAO_QTD.search(texto or "")
    if not achou:
        return None
    itens_txt, numero, unidade_txt = achou.groups()
    unidade, multiplicador = _UNIDADES_TEXTO[unidade_txt.lower()]
    quantidade = float(numero.replace(",", ".")) * multiplicador
    return quantidade, unidade, int(itens_txt) if itens_txt else 1


# ----------------------------------------------------------------------------
# Internet (isolada numa função só, para os testes trocarem por uma versão falsa)
# ----------------------------------------------------------------------------


def http_json(url: str, headers: Optional[dict] = None, timeout: float = 4.0) -> Optional[dict]:
    """GET que devolve o JSON, ou None se der qualquer problema (sem internet, 404, JSON ruim)."""
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
            return json.load(resposta)
    except Exception:
        return None


def _com_quantidade(gtin: str, nome: str, texto_qtd: str, fonte: str) -> ProdutoEncontrado:
    qtd = ler_quantidade(texto_qtd)
    if qtd:
        return ProdutoEncontrado(gtin, nome, qtd[0], qtd[1], qtd[2], fonte)
    return ProdutoEncontrado(gtin, nome, fonte=fonte)


def buscar_open_food_facts(gtin: str) -> Optional[ProdutoEncontrado]:
    url = f"https://world.openfoodfacts.org/api/v2/product/{gtin}.json?fields=product_name,brands,quantity"
    dados = http_json(url)
    if not dados or dados.get("status") != 1:
        return None
    p = dados.get("product") or {}
    nome = (p.get("product_name") or "").strip()
    if not nome:
        return None
    marca = (p.get("brands") or "").split(",")[0].strip()
    if marca and marca.lower() not in nome.lower():
        nome = f"{marca} {nome}"
    return _com_quantidade(gtin, nome, p.get("quantity") or "", "Open Food Facts")


def buscar_cosmos(gtin: str) -> Optional[ProdutoEncontrado]:
    """Esqueleto para a base Cosmos (Bluesoft). Só roda com COSMOS_TOKEN no ambiente.

    Atenção: ainda não foi testado com um token real. Confira os campos da resposta na
    documentação do Cosmos antes de confiar.
    """
    token = os.environ.get("COSMOS_TOKEN")
    if not token:
        return None
    dados = http_json(f"https://api.cosmos.bluesoft.com.br/gtins/{gtin}",
                      headers={"X-Cosmos-Token": token, "User-Agent": "Cosmos-API-Request"})
    if not dados or not dados.get("description"):
        return None
    return _com_quantidade(gtin, dados["description"].strip(), dados["description"], "Cosmos")


# ----------------------------------------------------------------------------
# A cascata
# ----------------------------------------------------------------------------


def buscar_produto(gtin: str) -> Optional[ProdutoEncontrado]:
    gtin = normalizar_gtin(gtin)
    guardado = banco.obter_produto(gtin)
    if guardado:
        return ProdutoEncontrado(gtin, guardado["nome"], guardado["quantidade"], guardado["unidade"] or "",
                                 1, "meu banco")
    for fonte in (buscar_open_food_facts, buscar_cosmos):
        achado = fonte(gtin)
        if achado:
            return achado
    return None
