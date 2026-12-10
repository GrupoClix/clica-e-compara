"""Banco de dados local (SQLite), para guardar produtos, consultas e o histórico de preços.

SQLite vem junto com o Python: não precisa instalar nada e o banco é um arquivo só
(dados/clica.db). É perfeito para estudar e testar. Para publicar na internet, a gente
troca só este arquivo (por PostgreSQL ou DynamoDB) e o resto do app continua igual.

Três tabelas:
    produtos      um registro por código de barras (nome, tamanho). Vira o "cadastro".
    consultas     cada vez que a pessoa toca em "Salva consulta".
    observacoes   cada oferta de uma consulta: loja, preço, data. É o histórico de preços.
"""

from __future__ import annotations

import csv
import io
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from .calculo import Grupo, Resultado
from .formatacao import fmt_num

RAIZ = Path(__file__).resolve().parent.parent

ESQUEMA = """
CREATE TABLE IF NOT EXISTS produtos (
    gtin        TEXT PRIMARY KEY,
    nome        TEXT NOT NULL,
    quantidade  REAL,
    unidade     TEXT,
    fonte       TEXT NOT NULL DEFAULT 'manual',
    criado_em   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS consultas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em   TEXT NOT NULL,
    produto     TEXT NOT NULL DEFAULT '',
    nome_uso    TEXT NOT NULL DEFAULT '',
    texto       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observacoes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    consulta_id  INTEGER NOT NULL REFERENCES consultas(id) ON DELETE CASCADE,
    gtin         TEXT,
    nome         TEXT NOT NULL DEFAULT '',
    loja         TEXT NOT NULL DEFAULT '',
    preco        REAL NOT NULL,
    quantidade   REAL NOT NULL,
    unidade      TEXT NOT NULL,
    itens        INTEGER NOT NULL DEFAULT 1,
    usos         REAL,
    promo_texto  TEXT NOT NULL DEFAULT '',
    efetivo      REAL NOT NULL,
    por_base     REAL NOT NULL,
    tipo         TEXT NOT NULL,
    criado_em    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_obs_gtin ON observacoes(gtin);
"""


def caminho_banco() -> Path:
    """Onde fica o arquivo. Dá pra mudar com a variável de ambiente CLICA_DB."""
    return Path(os.environ.get("CLICA_DB", RAIZ / "dados" / "clica.db"))


@contextmanager
def conectar() -> Iterator[sqlite3.Connection]:
    """Abre o banco, entrega a conexão, salva (commit) no fim e fecha. Se der erro, desfaz."""
    caminho = caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row          # permite ler colunas pelo nome: linha["preco"]
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def iniciar() -> None:
    with conectar() as con:
        con.executescript(ESQUEMA)


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ----------------------------------------------------------------------------
# Produtos (cadastro por código de barras)
# ----------------------------------------------------------------------------


def salvar_produto(gtin: str, nome: str, quantidade: Optional[float], unidade: str, fonte: str = "manual") -> None:
    """Cria ou atualiza o produto. Na segunda leitura do mesmo código, ele já aparece pronto."""
    if not gtin or not nome:
        return
    with conectar() as con:
        con.execute(
            """INSERT INTO produtos (gtin, nome, quantidade, unidade, fonte, criado_em)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(gtin) DO UPDATE SET
                   nome = excluded.nome, quantidade = excluded.quantidade,
                   unidade = excluded.unidade, fonte = excluded.fonte""",
            (gtin, nome, quantidade, unidade, fonte, agora()),
        )


def obter_produto(gtin: str) -> Optional[dict]:
    with conectar() as con:
        linha = con.execute("SELECT * FROM produtos WHERE gtin = ?", (gtin,)).fetchone()
    return dict(linha) if linha else None


def listar_produtos() -> list[dict]:
    """Produtos com o número de observações e o menor preço por unidade base já visto."""
    with conectar() as con:
        linhas = con.execute(
            """SELECT p.gtin, p.nome, p.quantidade, p.unidade, p.fonte,
                      COUNT(o.id) AS n_obs,
                      (SELECT o2.por_base FROM observacoes o2 WHERE o2.gtin = p.gtin ORDER BY o2.por_base LIMIT 1) AS menor,
                      (SELECT o2.loja     FROM observacoes o2 WHERE o2.gtin = p.gtin ORDER BY o2.por_base LIMIT 1) AS loja_menor,
                      (SELECT o2.tipo     FROM observacoes o2 WHERE o2.gtin = p.gtin ORDER BY o2.por_base LIMIT 1) AS tipo
               FROM produtos p LEFT JOIN observacoes o ON o.gtin = p.gtin
               GROUP BY p.gtin ORDER BY p.nome"""
        ).fetchall()
    return [dict(x) for x in linhas]


def historico_produto(gtin: str) -> list[dict]:
    with conectar() as con:
        linhas = con.execute(
            "SELECT * FROM observacoes WHERE gtin = ? ORDER BY criado_em DESC, id DESC", (gtin,)
        ).fetchall()
    return [dict(x) for x in linhas]


# ----------------------------------------------------------------------------
# Consultas
# ----------------------------------------------------------------------------


def salvar_consulta(produto: str, nome_uso: str, resultados: list[Resultado], grupos: list[Grupo], texto: str) -> int:
    """Guarda a consulta e cada oferta válida dela. Devolve o id da consulta."""
    momento = agora()
    with conectar() as con:
        cur = con.execute(
            "INSERT INTO consultas (criado_em, produto, nome_uso, texto) VALUES (?, ?, ?, ?)",
            (momento, produto, nome_uso, texto),
        )
        consulta_id = cur.lastrowid
        for r in resultados:
            if not r.valida:
                continue
            o = r.oferta
            con.execute(
                """INSERT INTO observacoes (consulta_id, gtin, nome, loja, preco, quantidade, unidade, itens,
                                            usos, promo_texto, efetivo, por_base, tipo, criado_em)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (consulta_id, o.gtin or None, o.nome, o.loja, o.preco, o.quantidade, o.unidade, o.itens,
                 o.usos, r.promo_texto, r.efetivo, r.por_base, r.tipo, momento),
            )
    return consulta_id


def listar_consultas(limite: int = 50) -> list[dict]:
    with conectar() as con:
        linhas = con.execute(
            "SELECT * FROM consultas ORDER BY criado_em DESC, id DESC LIMIT ?", (limite,)
        ).fetchall()
    return [dict(x) for x in linhas]


def apagar_consulta(consulta_id: int) -> None:
    with conectar() as con:
        con.execute("DELETE FROM consultas WHERE id = ?", (consulta_id,))   # apaga as observações junto


# ----------------------------------------------------------------------------
# Exportação (para abrir no Excel e mostrar a uma loja)
# ----------------------------------------------------------------------------


def exportar_csv() -> str:
    """CSV com ponto e vírgula e vírgula decimal, que é o jeito que o Excel brasileiro abre direto."""
    with conectar() as con:
        linhas = con.execute(
            """SELECT o.criado_em, o.gtin, COALESCE(p.nome, '') AS produto, o.nome, o.loja, o.preco, o.quantidade,
                      o.unidade, o.itens, o.promo_texto, o.efetivo, o.por_base, o.tipo, o.usos
               FROM observacoes o LEFT JOIN produtos p ON p.gtin = o.gtin
               ORDER BY o.criado_em DESC, o.id DESC"""
        ).fetchall()
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "codigo_de_barras", "produto", "oferta", "loja", "preco", "quantidade", "unidade",
                       "itens", "promocao", "preco_efetivo", "preco_por_kg_L_unid", "tipo", "usos"])
    for x in linhas:
        escritor.writerow([
            x["criado_em"], x["gtin"] or "", x["produto"], x["nome"], x["loja"],
            fmt_num(x["preco"]), fmt_num(x["quantidade"]), x["unidade"], x["itens"], x["promo_texto"],
            f"{x['efetivo']:.2f}".replace(".", ","), f"{x['por_base']:.4f}".replace(".", ","), x["tipo"],
            fmt_num(x["usos"]) if x["usos"] else "",
        ])
    return saida.getvalue()
