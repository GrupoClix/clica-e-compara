"""Transforma os grupos calculados em frases e em dados prontos para a tela.

O calculo.py devolve números. Aqui viram texto: "R$ 5,98/L", "11% mais caro" etc.
O template (HTML) só desenha o que vem daqui, sem fazer conta nem decidir nada.
"""

from __future__ import annotations

from .calculo import TIPOS, UNIDADES, Grupo, Resultado, pct_mais_caro
from .formatacao import dinheiro, fmt_num


def contexto(g: Grupo) -> tuple[str, str]:
    """Devolve (palavra da frase, abreviação do preço): ('litro', 'L') ou ('lavagem', 'lavagem')."""
    t = TIPOS[g.tipo]
    return (g.nome_uso, g.nome_uso) if g.modo == "uso" else (t["por"], t["abrev"])


def texto_qtd(r: Resultado) -> str:
    o = r.oferta
    rotulo = UNIDADES[o.unidade][2]
    return f"{fmt_num(o.quantidade)} {rotulo}" + (f" x {o.itens}" if o.itens > 1 else "")


def nome_de(r: Resultado) -> str:
    """'Becker, 5 L'. Sem marca, vira 'Oferta A, 5 L'."""
    return f"{r.oferta.nome or 'Oferta ' + r.letra}, {texto_qtd(r)}"


def nome_com_loja(r: Resultado) -> str:
    return nome_de(r) + (f" ({r.oferta.loja})" if r.oferta.loja else "")


def detalhe(r: Resultado, g: Grupo) -> str:
    t = TIPOS[r.tipo]
    partes = [f"{texto_qtd(r)} por {dinheiro(r.oferta.preco)}."]
    if r.promo_texto:
        partes.append(f"{r.promo_texto}: cada uma sai {dinheiro(r.efetivo)}.")
    if r.oferta.usos:
        if g.modo == "uso":
            partes.append(f"{dinheiro(r.por_base)} por {t['abrev']}.")
        else:
            partes.append(f"{dinheiro(r.efetivo / r.oferta.usos)} por {g.nome_uso}.")
    if t["cem"]:
        partes.append(f"{dinheiro(r.por_base / t['cem'])} por {t['rotulo_cem']}.")
    return " ".join(partes)


def visao_grupos(grupos: list[Grupo]) -> list[dict]:
    """Um dicionário simples por grupo, que o template e a API JSON usam do mesmo jeito."""
    visao = []
    for g in grupos:
        por, abrev = contexto(g)
        melhor, pior = g.ranking[0], g.ranking[-1]
        resto = g.ranking[2 if g.empate else 1:]
        visao.append({
            "titulo": TIPOS[g.tipo]["titulo"],
            "tipo": g.tipo,
            "modo": g.modo,
            "avisos": g.avisos,
            "empate": g.empate,
            "flagra": g.flagra,
            "por": por,
            "abrev": abrev,
            "nome": nome_de(melhor) + (" e " + nome_de(g.ranking[1]) if g.empate else ""),
            "loja": "" if g.empate else melhor.oferta.loja,
            "preco": dinheiro(melhor.ref),
            "economia": dinheiro(pior.ref - melhor.ref),
            "detalhe": detalhe(melhor, g),
            "outros": [
                {
                    "nome": nome_de(r),
                    "loja": r.oferta.loja,
                    "detalhe": detalhe(r, g),
                    "valor": dinheiro(r.ref),
                    "pct": pct_mais_caro(r, melhor),
                }
                for r in resto
            ],
        })
    return visao


def texto_para_copiar(grupos: list[Grupo], produto: str = "") -> str:
    """O texto curto do botão "Copia a oferta", sem emoji, pra colar no WhatsApp."""
    linhas = ["Clica e Compara" + (f": {produto}" if produto else "")]
    for g in grupos:
        por, abrev = contexto(g)
        melhor = g.ranking[0]
        if g.empate:
            linhas.append(f"Empate: {nome_com_loja(melhor)} e {nome_com_loja(g.ranking[1])}, a {dinheiro(melhor.ref)}/{abrev}")
            continue
        linhas.append(f"Melhor compra: {nome_com_loja(melhor)}, a {dinheiro(melhor.ref)}/{abrev}")
        if melhor.promo_texto:
            linhas.append(f"(com promoção: {melhor.promo_texto})")
        for r in g.ranking[1:]:
            linhas.append(f"{nome_com_loja(r)}: {dinheiro(r.ref)}/{abrev}, {pct_mais_caro(r, melhor)}% mais caro")
        if g.flagra:
            linhas.append(f"Flagra: a embalagem maior sai mais cara por {por}.")
    linhas.append("Compara só o preço, não a qualidade.")
    return "\n".join(linhas)
