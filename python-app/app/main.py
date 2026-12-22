"""O site: rotas (endereços) e o que cada uma faz.

Como rodar (dentro da pasta python-app):
    uvicorn app.main:app --reload
e abrir http://127.0.0.1:8000

Mapa das rotas:
    GET  /                       formulário vazio (ou com o exemplo: /?exemplo=1)
    POST /                       trata os botões do formulário: compara, adiciona, tira, busca código, atalho de categoria, salva
    GET  /historico              consultas salvas
    POST /historico/{id}/apagar  apaga uma consulta
    GET  /produtos               produtos cadastrados e o menor preço já visto
    GET  /produto/{gtin}         histórico de preços de um código de barras
    GET  /exportar.csv           todas as observações, para abrir no Excel
    GET  /api/produto/{gtin}     JSON: busca o produto pelo código (usada pelo site e por futuros apps)
    POST /api/comparar           JSON: faz a comparação, sem tela (para integrar com outros sistemas)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import banco, formulario, produtos
from .calculo import MAX_OFERTAS, TIPOS, UNIDADES, Oferta, calcular, comparar, tipo_de_promo
from .formatacao import dinheiro, fmt_num
from .textos import texto_para_copiar, visao_grupos

PASTA = Path(__file__).resolve().parent


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    banco.iniciar()          # cria as tabelas na primeira vez
    yield


app = FastAPI(title="Clica e Compara", lifespan=ciclo_de_vida)
app.mount("/static", StaticFiles(directory=PASTA / "static"), name="static")
modelos = Jinja2Templates(directory=PASTA / "templates")


# Funções que os templates podem chamar: {{ valor | dinheiro }}
def data_br(texto: str) -> str:
    """'2026-12-10 14:30:00' -> '10/12/2026 14:30'."""
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return texto or ""


modelos.env.filters["dinheiro"] = dinheiro
modelos.env.filters["num"] = fmt_num
modelos.env.filters["data_br"] = data_br
modelos.env.globals["UNIDADES"] = UNIDADES
modelos.env.globals["TIPOS"] = TIPOS


# ----------------------------------------------------------------------------
# Página principal
# ----------------------------------------------------------------------------


def pagina(request: Request, produto: str, nome_uso: str, campos: list[dict], mensagem: str = "") -> HTMLResponse:
    """Calcula tudo a partir do formulário atual e desenha a página."""
    ofertas = [formulario.para_oferta(c) for c in campos]
    resultados = calcular(ofertas)
    grupos = comparar(resultados, nome_uso or "uso")
    contexto = {
        "produto": produto,
        "nome_uso": nome_uso,
        "campos": campos,
        "n": len(campos),
        "avisos_promo": [r.erro_promo for r in resultados],
        "n_validas": sum(1 for r in resultados if r.valida),
        "visao": visao_grupos(grupos),
        "texto": texto_para_copiar(grupos, produto) if grupos else "",
        "mensagem": mensagem,
        "max_ofertas": MAX_OFERTAS,
        "ativo": "comparar",
        "atalhos": formulario.ATALHOS,
        "atalho_ativo": next((x["chave"] for x in formulario.ATALHOS if x["produto"].lower() == produto.lower()), ""),
    }
    return modelos.TemplateResponse(request, "index.html", contexto)


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request, exemplo: int = 0):
    if exemplo:
        campos, produto, nome_uso = formulario.exemplo()
        return pagina(request, produto, nome_uso, campos)
    return pagina(request, "", "", [formulario.vazio(), formulario.vazio()])


@app.post("/", response_class=HTMLResponse)
async def tratar_formulario(request: Request):
    form = await request.form()
    produto = str(form.get("produto", "")).strip()[:80]
    nome_uso = str(form.get("nome_uso", "")).strip().lower()[:20]
    campos = formulario.ler_campos(form)
    acao = str(form.get("acao", "comparar"))
    mensagem = ""

    if acao == "add":
        if len(campos) < MAX_OFERTAS:
            campos.append(formulario.vazio())
    elif acao.startswith("del:"):
        indice = int(acao[4:]) if acao[4:].isdigit() else -1
        if len(campos) > 2 and 0 <= indice < len(campos):
            campos.pop(indice)
    elif acao == "limpar":
        return pagina(request, "", "", [formulario.vazio(), formulario.vazio()])
    elif acao.startswith("buscar:"):
        indice = int(acao[7:]) if acao[7:].isdigit() else -1
        if 0 <= indice < len(campos):
            produto, mensagem = buscar_no_cartao(campos[indice], produto)
    elif acao.startswith("atalho:"):
        for atalho in formulario.ATALHOS:
            if atalho["chave"] == acao[7:]:
                produto, nome_uso = atalho["produto"], atalho["uso"]
    elif acao == "salvar":
        mensagem = salvar(campos, produto, nome_uso)

    return pagina(request, produto, nome_uso, campos, mensagem)


def buscar_no_cartao(c: dict, produto: str) -> tuple[str, str]:
    """Procura o código de barras do cartão e preenche o que achar. Devolve (produto, mensagem)."""
    gtin = produtos.normalizar_gtin(c["gtin"])
    c["gtin"] = gtin
    if not produtos.gtin_valido(gtin):
        return produto, "Esse código não parece válido. Confere os números (8, 12, 13 ou 14 dígitos)."
    achado = produtos.buscar_produto(gtin)
    if not achado:
        return produto, "Não achei esse código. Preenche aqui e salva a consulta: da próxima vez eu lembro."
    c["nome"] = c["nome"] or achado.nome
    if achado.quantidade:
        c["qtd"] = fmt_num(achado.quantidade)
        c["un"] = achado.unidade if achado.unidade in UNIDADES else c["un"]
    if achado.itens > 1 and not c["itens"]:
        c["itens"] = str(achado.itens)
    return produto or achado.nome, f"Achei: {achado.nome} (fonte: {achado.fonte})."


def salvar(campos: list[dict], produto: str, nome_uso: str) -> str:
    resultados = calcular([formulario.para_oferta(c) for c in campos])
    grupos = comparar(resultados, nome_uso or "uso")
    if not grupos:
        return "Preenche pelo menos duas ofertas do mesmo tipo antes de salvar."
    banco.salvar_consulta(produto, nome_uso, resultados, grupos, texto_para_copiar(grupos, produto))
    # Cada código de barras com nome vira um cadastro, para a próxima leitura já vir pronta.
    for r in resultados:
        o = r.oferta
        if r.valida and produtos.gtin_valido(o.gtin):
            banco.salvar_produto(produtos.normalizar_gtin(o.gtin), o.nome or produto, o.quantidade, o.unidade)
    return "Consulta salva no histórico."


# ----------------------------------------------------------------------------
# Histórico e produtos
# ----------------------------------------------------------------------------


@app.get("/historico", response_class=HTMLResponse)
def historico(request: Request):
    contexto = {"consultas": banco.listar_consultas(), "ativo": "historico"}
    return modelos.TemplateResponse(request, "historico.html", contexto)


@app.post("/historico/{consulta_id}/apagar")
def apagar(consulta_id: int):
    banco.apagar_consulta(consulta_id)
    return RedirectResponse("/historico", status_code=303)


@app.get("/produtos", response_class=HTMLResponse)
def lista_de_produtos(request: Request):
    contexto = {"produtos": banco.listar_produtos(), "ativo": "produtos"}
    return modelos.TemplateResponse(request, "produtos.html", contexto)


@app.get("/produto/{gtin}", response_class=HTMLResponse)
def detalhe_do_produto(request: Request, gtin: str):
    produto = banco.obter_produto(gtin)
    if not produto:
        raise HTTPException(status_code=404, detail="Produto não cadastrado.")
    observacoes = banco.historico_produto(gtin)
    menor = min(observacoes, key=lambda x: x["por_base"]) if observacoes else None
    contexto = {"produto": produto, "observacoes": observacoes, "menor": menor, "ativo": "produtos"}
    return modelos.TemplateResponse(request, "produto.html", contexto)


@app.get("/exportar.csv")
def exportar():
    conteudo = "﻿" + banco.exportar_csv()           # BOM: o Excel reconhece os acentos
    return Response(conteudo, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="clica-e-compara.csv"'})


# ----------------------------------------------------------------------------
# API em JSON (o mesmo cálculo, sem tela)
# ----------------------------------------------------------------------------


@app.get("/api/produto/{gtin}")
def api_produto(gtin: str):
    gtin = produtos.normalizar_gtin(gtin)
    if not produtos.gtin_valido(gtin):
        raise HTTPException(status_code=422, detail="Código de barras inválido.")
    achado = produtos.buscar_produto(gtin)
    if not achado:
        raise HTTPException(status_code=404, detail="Produto não encontrado.")
    return achado.__dict__


class OfertaEntrada(BaseModel):
    """O Pydantic valida os dados que chegam: tipos, limites e campos obrigatórios."""
    preco: float = Field(gt=0)
    quantidade: float = Field(gt=0)
    unidade: Literal["g", "kg", "ml", "L", "un"] = "g"
    nome: str = Field("", max_length=80)
    loja: str = Field("", max_length=80)
    itens: int = Field(1, ge=1)
    usos: Optional[float] = Field(None, gt=0)
    leve: Optional[int] = None
    pague: Optional[int] = None
    seg: Optional[float] = None
    desc: Optional[float] = None
    cash: Optional[float] = None


class ComparacaoEntrada(BaseModel):
    produto: str = Field("", max_length=80)
    nome_uso: str = Field("uso", max_length=20)
    ofertas: list[OfertaEntrada] = Field(min_length=2, max_length=MAX_OFERTAS)


@app.post("/api/comparar")
def api_comparar(dados: ComparacaoEntrada):
    ofertas = [
        Oferta(**o.model_dump(), promo=tipo_de_promo(o.leve, o.pague, o.seg))
        for o in dados.ofertas
    ]
    grupos = comparar(calcular(ofertas), dados.nome_uso)
    return JSONResponse({
        "grupos": visao_grupos(grupos),
        "texto": texto_para_copiar(grupos, dados.produto) if grupos else "",
    })
