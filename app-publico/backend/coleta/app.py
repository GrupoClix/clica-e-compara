"""Coleta anônima de consultas do Clica e Compara.

Recebe um POST em /api/consulta (via CloudFront), valida e grava no DynamoDB.
Só grava se a pessoa deu consentimento. Não guarda IP nem cabeçalhos.
"""
import base64
import hmac
import json
import os
import re
import time
import uuid
from decimal import Decimal

MAX_BYTES = 8 * 1024
TABELA = os.environ.get("TABELA", "")
SEGREDO = os.environ.get("ORIGEM_SEGREDO", "")
TTL_DIAS = int(os.environ.get("TTL_DIAS", "730"))
UNIDADES = {"g", "kg", "ml", "L", "un"}
TIPOS = {"massa", "volume", "un"}
CID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

_tabela = None


def tabela():
    global _tabela
    if _tabela is None:
        import boto3
        _tabela = boto3.resource("dynamodb").Table(TABELA)
    return _tabela


def resp(codigo, corpo=None):
    r = {"statusCode": codigo, "headers": {"cache-control": "no-store"}}
    if corpo is not None:
        r["headers"]["content-type"] = "application/json"
        r["body"] = json.dumps(corpo)
    return r


def txt(v, n=80):
    s = re.sub(r"[\x00-\x1f\x7f]", "", str(v if v is not None else ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def num(v, maximo=1e9):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("numero")
    if v != v or v < 0 or v > maximo:
        raise ValueError("faixa")
    return Decimal(str(round(float(v), 4)))


def valida(d):
    if not isinstance(d, dict) or d.get("consent") is not True:
        raise ValueError("sem consentimento")
    cid = d.get("cid")
    if not isinstance(cid, str) or not CID_RE.match(cid):
        raise ValueError("cid")
    ofertas = d.get("ofertas")
    grupos = d.get("grupos")
    if not isinstance(ofertas, list) or not 1 <= len(ofertas) <= 10:
        raise ValueError("ofertas")
    if not isinstance(grupos, list) or len(grupos) > 6:
        raise ValueError("grupos")
    saida_of = []
    for o in ofertas:
        if not isinstance(o, dict):
            raise ValueError("oferta")
        un = o.get("un")
        saida_of.append({
            "marca": txt(o.get("marca")), "loja": txt(o.get("loja")),
            "preco": num(o.get("preco"), 100000), "qtd": num(o.get("qtd"), 1e7),
            "un": un if un in UNIDADES else "outra",
            "itens": num(o.get("itens", 1), 10000), "usos": num(o.get("usos", 0), 100000),
            "promo": txt(o.get("promo"), 160),
        })
    saida_gr = []
    for g in grupos:
        if not isinstance(g, dict) or not isinstance(g.get("ordem"), list) or len(g["ordem"]) > 10:
            raise ValueError("grupo")
        saida_gr.append({
            "tipo": g.get("tipo") if g.get("tipo") in TIPOS else "outro",
            "modo": "uso" if g.get("modo") == "uso" else "base",
            "empate": bool(g.get("empate")), "flagra": bool(g.get("flagra")),
            "ordem": [{"marca": txt(r.get("marca")), "loja": txt(r.get("loja")),
                       "ref": num(r.get("ref"), 1e9)} for r in g["ordem"] if isinstance(r, dict)],
        })
    return {
        "cid": cid, "categoria": txt(d.get("categoria"), 20) or "outra",
        "produto": txt(d.get("produto")), "uso": txt(d.get("uso"), 20),
        "ofertas": saida_of, "grupos": saida_gr,
    }


def handler(event, _ctx=None):
    cab = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if not SEGREDO or not hmac.compare_digest(cab.get("x-origin-verify", ""), SEGREDO):
        return resp(403)
    metodo = (event.get("requestContext", {}).get("http", {}) or {}).get("method", "")
    if metodo != "POST":
        return resp(405)
    corpo = event.get("body") or ""
    if event.get("isBase64Encoded"):
        try:
            corpo = base64.b64decode(corpo).decode("utf-8")
        except Exception:
            return resp(400)
    if len(corpo.encode("utf-8")) > MAX_BYTES:
        return resp(413)
    try:
        item = valida(json.loads(corpo))
    except (ValueError, TypeError):
        return resp(400)
    agora = int(time.time())
    item.update({
        "pk": time.strftime("%Y-%m-%d", time.gmtime(agora)),
        "sk": "%d#%s" % (agora, uuid.uuid4().hex[:12]),
        "ttl": agora + TTL_DIAS * 86400,
        "v": 1,
    })
    try:
        tabela().put_item(Item=item)
    except Exception as e:  # limite de escrita ou falha: não vaza detalhe
        nome = getattr(getattr(e, "response", None), "get", lambda *_: None)("Error") or {}
        if (nome.get("Code") if isinstance(nome, dict) else "") in (
                "ProvisionedThroughputExceededException", "ThrottlingException"):
            return resp(429)
        return resp(500)
    return resp(204)
