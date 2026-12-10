"""O coração do app: promoção, preço efetivo, preço por kg/litro/unidade/uso e ranking.

Este módulo não sabe nada de web, banco ou tela. Recebe uma lista de Oferta e devolve
grupos já ordenados. Por isso dá para testar sozinho e reaproveitar em qualquer lugar
(site, API, função na AWS, linha de comando).

Ordem de leitura:
    1. Dados:       Oferta (o que a pessoa digita), Resultado e Grupo (o que calculamos)
    2. Cálculo:     promoção -> preço efetivo -> preço por unidade base
    3. Comparação:  ranking, empate, "flagra" e "% mais caro"
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .formatacao import arredondar, dinheiro, fmt_num

MAX_OFERTAS = 8

# ----------------------------------------------------------------------------
# 1. DADOS
# ----------------------------------------------------------------------------

# Cada unidade pertence a um tipo e tem um fator para a unidade base (kg, litro, unidade).
# Exemplo: 500 g = 500 x 0,001 = 0,5 kg.   (tipo, fator, rótulo na tela)
UNIDADES = {
    "g":  ("massa", 0.001, "g"),
    "kg": ("massa", 1.0, "kg"),
    "ml": ("volume", 0.001, "ml"),
    "L":  ("volume", 1.0, "L"),
    "un": ("un", 1.0, "unid."),
}

# Como cada tipo aparece nas frases. 'cem' é o divisor do preço "por 100 g / 100 ml".
TIPOS = {
    "massa":  {"titulo": "Peso",    "por": "kg",      "abrev": "kg",    "cem": 10, "rotulo_cem": "100 g"},
    "volume": {"titulo": "Volume",  "por": "litro",   "abrev": "L",     "cem": 10, "rotulo_cem": "100 ml"},
    "un":     {"titulo": "Unidade", "por": "unidade", "abrev": "unid.", "cem": 0,  "rotulo_cem": ""},
}


@dataclass
class Oferta:
    """O que a pessoa digita em cada cartão. Só preço e quantidade são obrigatórios."""
    preco: float                      # preço da embalagem, em reais
    quantidade: float                 # quanto vem na embalagem (ex.: 3 para 3 L)
    unidade: str = "g"                # g, kg, ml, L ou un
    nome: str = ""                    # marca ou nome (opcional)
    loja: str = ""                    # loja (opcional)
    gtin: str = ""                    # código de barras (opcional)
    itens: int = 1                    # embalagens iguais juntas (fardo de 6 latas = 6)
    usos: Optional[float] = None      # quantos usos rende (ex.: 40 lavagens)
    promo: str = ""                   # "", "lp" (leve X, pague Y) ou "seg" (desconto na 2ª unidade)
    leve: Optional[int] = None
    pague: Optional[int] = None
    seg: Optional[float] = None       # % de desconto na 2ª unidade
    desc: Optional[float] = None      # % de desconto extra (cartão da loja)
    cash: Optional[float] = None      # cashback em reais, por embalagem


@dataclass
class Resultado:
    """O que calculamos para cada oferta."""
    letra: str
    oferta: Oferta
    valida: bool
    efetivo: float = 0.0              # preço da embalagem depois da promoção
    promo_texto: str = ""             # descrição da promoção aplicada
    erro_promo: str = ""              # mensagem quando a promoção é inválida
    tipo: str = ""                    # massa, volume ou un
    total: float = 0.0                # quantidade total na unidade base (kg, L, unid.)
    por_base: float = 0.0             # preço por kg / litro / unidade
    ref: float = 0.0                  # valor usado para comparar (por base ou por uso)


@dataclass
class Grupo:
    """Um grupo de ofertas do mesmo tipo (peso, volume ou unidade), já em ordem."""
    tipo: str
    ranking: list[Resultado]          # da mais barata para a mais cara
    modo: str                         # "base" (por kg/L/unid.) ou "uso" (por lavagem etc.)
    empate: bool
    flagra: bool
    nome_uso: str = "uso"
    avisos: list[str] = field(default_factory=list)


# ----------------------------------------------------------------------------
# 2. CÁLCULO
# ----------------------------------------------------------------------------


def tipo_de_promo(leve: Optional[int], pague: Optional[int], seg: Optional[float]) -> str:
    """Descobre qual promoção a pessoa preencheu: 'lp', 'seg' ou '' (nenhuma)."""
    if leve is not None or pague is not None:
        return "lp"
    if seg is not None:
        return "seg"
    return ""


def aplicar_promocao(o: Oferta) -> tuple[float, float, str, str]:
    """Calcula o efeito da promoção. Devolve (fator, cashback, texto, erro).

    Preço efetivo da embalagem = preço x fator - cashback

    - Leve X, pague Y:       fator x (Y / X).             Ex.: leve 3, pague 2 -> x 0,6667
    - 2ª unidade com D% off: fator x (1 - D / 200).       Comprando duas, a média cai D/2 %
    - Desconto extra E%:     fator x (1 - E / 100).
    - Cashback C:            tira C reais de cada embalagem.

    Promoção inválida é ignorada (fator 1, sem cashback) e volta uma mensagem de erro.
    """
    fator, cash, textos, erro = 1.0, 0.0, [], ""

    if o.promo == "lp" and (o.leve is not None or o.pague is not None):
        leve, pague = o.leve, o.pague
        if leve is not None and pague is not None and leve >= 2 and 1 <= pague < leve:
            fator *= pague / leve
            textos.append(f"Leve {leve}, pague {pague}")
        else:
            erro = erro or "Pra valer, leve precisa ser maior que pague. Ex.: leve 3, pague 2."
    elif o.promo == "seg" and o.seg is not None:
        if 0 < o.seg <= 100:
            fator *= 1 - o.seg / 200
            textos.append(f"{fmt_num(o.seg)}% na 2ª unidade, comprando 2")
        else:
            erro = erro or "O desconto da 2ª unidade tem que ficar entre 0 e 100%."

    if o.desc is not None:
        if 0 < o.desc < 100:
            fator *= 1 - o.desc / 100
            textos.append(f"{fmt_num(o.desc)}% de desconto extra")
        else:
            erro = erro or "O desconto extra tem que ficar entre 0 e 100%."

    if o.cash is not None:
        if 0 < o.cash and (o.preco <= 0 or o.preco * fator - o.cash > 0):
            cash = o.cash
            textos.append(f"{dinheiro(o.cash)} de cashback")
        else:
            erro = erro or "O cashback precisa ser maior que zero e menor que o preço."

    if erro:                                    # promoção inválida: ignora tudo
        return 1.0, 0.0, "", erro
    return fator, cash, " + ".join(textos), ""


def calcular(ofertas: list[Oferta]) -> list[Resultado]:
    """Para cada oferta: valida, aplica a promoção e converte para a unidade base."""
    letras = "ABCDEFGH"
    resultados = []
    for i, o in enumerate(ofertas):
        tipo, fator_unidade, _ = UNIDADES[o.unidade]
        valida = o.preco > 0 and o.quantidade > 0 and o.itens >= 1
        r = Resultado(letra=letras[i], oferta=o, valida=valida, tipo=tipo)
        if valida:
            fator, cash, texto, erro = aplicar_promocao(o)
            r.erro_promo = erro
            r.promo_texto = texto
            r.efetivo = max(o.preco * fator - cash, 0.01)
            # preço por unidade base = preço efetivo / (quantidade x itens x fator da unidade)
            r.total = o.quantidade * o.itens * fator_unidade
            r.por_base = r.efetivo / r.total
        resultados.append(r)
    return resultados


# ----------------------------------------------------------------------------
# 3. COMPARAÇÃO
# ----------------------------------------------------------------------------


def comparar(resultados: list[Resultado], nome_uso: str = "uso") -> list[Grupo]:
    """Separa por tipo (não dá pra comparar kg com litro) e monta o ranking de cada grupo."""
    grupos = []
    validas = [r for r in resultados if r.valida]
    for tipo in ("massa", "volume", "un"):
        arr = [r for r in validas if r.tipo == tipo]
        if len(arr) < 2:
            continue                  # com uma só oferta não há o que comparar
        grupos.append(montar_grupo(tipo, arr, nome_uso))
    return grupos


def montar_grupo(tipo: str, arr: list[Resultado], nome_uso: str) -> Grupo:
    # Compara por uso só quando TODAS as ofertas do grupo dizem quantos usos rendem.
    # Senão estaríamos comparando coisas diferentes.
    por_uso = all(r.oferta.usos and r.oferta.usos > 0 for r in arr)
    modo = "uso" if por_uso else "base"
    for r in arr:
        r.ref = r.efetivo / r.oferta.usos if por_uso else r.por_base
    arr.sort(key=lambda r: r.ref)

    melhor = arr[0]
    # Empate: a diferença entre as duas mais baratas é menor que 0,5%
    empate = arr[1].ref / melhor.ref - 1 < 0.005
    # Flagra: a embalagem de maior quantidade total NÃO é a melhor compra
    maior = max(arr, key=lambda r: r.total)
    flagra = (not empate) and maior is not melhor and maior.ref / melhor.ref - 1 >= 0.005

    avisos = []
    if not por_uso and any(r.oferta.usos for r in arr):
        avisos.append(f"Põe os usos de todas as ofertas pra comparar por {nome_uso}.")
    return Grupo(tipo, arr, modo, empate, flagra, nome_uso, avisos)


def pct_mais_caro(r: Resultado, melhor: Resultado) -> int:
    """% mais caro = (valor da oferta / valor da melhor - 1) x 100, no mínimo 1%."""
    return max(1, int(arredondar((r.ref / melhor.ref - 1) * 100, 0)))
