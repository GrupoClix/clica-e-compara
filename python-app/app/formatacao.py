"""Formatação e leitura de números no padrão brasileiro.

Aqui não tem regra de negócio: só converter texto em número (o que a pessoa digita)
e número em texto (o que aparece na tela).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional


def arredondar(valor: float, casas: int) -> Decimal:
    """Arredonda como a gente aprende na escola: 0,5 sobe (half up).

    O round() do Python usa outra regra (arredonda para o par mais próximo),
    então usamos Decimal para o resultado ficar igual ao da versão em JavaScript.
    """
    return Decimal(repr(valor)).quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)


def dinheiro(valor: float) -> str:
    """R$ 1.234,56. Abaixo de R$ 1,00 mostra 3 casas (R$ 0,332), porque os centavos
    sozinhos esconderiam a diferença entre ofertas baratas."""
    casas = 3 if valor < 1 else 2
    texto = f"{arredondar(valor, casas):,.{casas}f}"                      # 1,234.56
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")   # 1.234,56
    return "R$ " + texto


def fmt_num(valor: float) -> str:
    """Número com até 3 casas, sem zeros sobrando: 5 -> '5', 0.75 -> '0,75'."""
    texto = f"{arredondar(valor, 3):f}".rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def ler_numero(texto: str) -> Optional[float]:
    """Converte o que a pessoa digitou em número. Aceita '33,90', '1.234,50' e '7.5'.

    Devolve None quando não dá para entender (o app trata como campo vazio).
    """
    texto = (texto or "").strip().replace(" ", "")
    if not texto:
        return None
    if "," in texto:                       # vírgula é decimal; pontos são milhar
        texto = texto.replace(".", "").replace(",", ".")
    elif texto.count(".") >= 1 and all(len(p) == 3 for p in texto.split(".")[1:]) and 1 <= len(texto.split(".")[0]) <= 3:
        texto = texto.replace(".", "")     # '1.500' = mil e quinhentos
    try:
        return float(texto)
    except ValueError:
        return None
