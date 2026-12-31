"""Acesso ao Supabase pelo coletor (somente no GitHub Actions, com a chave de serviço).

O Supabase guarda o que NÃO pode ir para o repositório público:
  * public.radar_ofertas  — base de ofertas TLS (JSON privado), id = 'atual';
  * public.radar_export   — dados classificados exibidos no site (lidos só após login), inclusive a
                            base da Análise de Compras (nome 'analise');
  * public.planos_ti_docs — documentos de planejamento de TI por órgão (Análise de Compras).

Variáveis de ambiente: SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY (secret do repositório).
A chave nunca é impressa nem gravada.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests

PARTE_MAX_BYTES = 1_500_000  # cada linha de radar_export guarda ~1,5 MB de JSON


class SupabaseError(RuntimeError):
    pass


def _cfg() -> tuple[str, dict[str, str]]:
    url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not url or not key:
        raise SupabaseError("SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY não definidas")
    headers = {"apikey": key, "Content-Type": "application/json"}
    if key.startswith("eyJ"):  # chave legada (JWT): o gateway também exige Authorization
        headers["Authorization"] = f"Bearer {key}"
    return url, headers


def _check(r: requests.Response, what: str) -> None:
    if r.status_code >= 300:
        raise SupabaseError(f"{what}: HTTP {r.status_code} {r.text[:300]}")


def fetch_ofertas() -> dict[str, Any] | None:
    url, h = _cfg()
    r = requests.get(f"{url}/rest/v1/radar_ofertas", params={"id": "eq.atual", "select": "data"}, headers=h, timeout=60)
    _check(r, "leitura da base de ofertas")
    rows = r.json()
    return rows[0]["data"] if rows else None


def fetch_base(nome: str) -> dict[str, Any] | None:
    """Bases privadas da equipe (tabela radar_bases): 'atestados' e 'territorios'."""
    url, h = _cfg()
    r = requests.get(f"{url}/rest/v1/radar_bases", params={"id": f"eq.{nome}", "select": "data"}, headers=h, timeout=120)
    _check(r, f"leitura da base {nome}")
    rows = r.json()
    return rows[0]["data"] if rows else None


def fetch_planos_docs() -> list[dict[str, Any]]:
    """Documentos de planejamento de TI por órgão (Análise de Compras), tabela planos_ti_docs."""
    url, h = _cfg()
    out: list[dict[str, Any]] = []
    while True:   # o PostgREST pagina em 1.000 linhas
        r = requests.get(f"{url}/rest/v1/planos_ti_docs", params={"select": "*", "order": "id"},
                         headers={**h, "Range-Unit": "items", "Range": f"{len(out)}-{len(out) + 999}"}, timeout=120)
        _check(r, "leitura de planos_ti_docs")
        page = r.json()
        out += page
        if len(page) < 1000:
            return out


def fetch_planos_analises(colunas: str = "*") -> list[dict[str, Any]]:
    """Resultado da leitura por regras dos planos (tabela planos_ti_analises; conteúdo comercial)."""
    url, h = _cfg()
    out: list[dict[str, Any]] = []
    while True:
        r = requests.get(f"{url}/rest/v1/planos_ti_analises", params={"select": colunas, "order": "id"},
                         headers={**h, "Range-Unit": "items", "Range": f"{len(out)}-{len(out) + 999}"}, timeout=120)
        _check(r, "leitura de planos_ti_analises")
        page = r.json()
        out += page
        if len(page) < 1000:
            return out


def gravar_planos_analises(linhas: list[dict[str, Any]]) -> int:
    """Upsert por (órgão, tipo). Só a chave de serviço grava (o site só lê)."""
    if not linhas:
        return 0
    url, h = _cfg()
    r = requests.post(f"{url}/rest/v1/planos_ti_analises", params={"on_conflict": "orgao_cnpj,tipo"},
                      headers={**h, "Prefer": "resolution=merge-duplicates,return=minimal"}, json=linhas, timeout=120)
    _check(r, "gravação de planos_ti_analises")
    return len(linhas)


def _partes(items: list[dict]) -> list[list[dict]]:
    partes: list[list[dict]] = [[]]
    tam = 0
    for it in items:
        n = len(json.dumps(it, ensure_ascii=False, separators=(",", ":")).encode())
        if partes[-1] and tam + n > PARTE_MAX_BYTES:
            partes.append([])
            tam = 0
        partes[-1].append(it)
        tam += n
    return partes


def publicar_export(export_dir: Path) -> dict[str, int]:
    """Envia opportunities.json, atas.json e meta.json para public.radar_export.
    Grava todas as partes novas e só então apaga as partes excedentes da versão anterior."""
    url, h = _cfg()
    d = Path(export_dir)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    gerado = meta.get("gerado_em")
    resumo: dict[str, int] = {}
    arquivos = [("oportunidades", "opportunities.json"), ("atas", "atas.json")]
    if (d / "analise.json").exists():   # Análise de Compras (território comercial: só no Supabase)
        arquivos.append(("analise", "analise.json"))
    for nome, arq in arquivos:
        items = json.loads((d / arq).read_text(encoding="utf-8")).get("items") or []
        partes = _partes(items)
        rows = [{"nome": nome, "parte": i, "gerado_em": gerado, "data": {"items": p}} for i, p in enumerate(partes)]
        for row in rows:  # uma requisição por parte (limita o tamanho de cada envio)
            r = requests.post(f"{url}/rest/v1/radar_export", params={"on_conflict": "nome,parte"},
                              headers={**h, "Prefer": "resolution=merge-duplicates,return=minimal"},
                              data=json.dumps([row], ensure_ascii=False).encode(), timeout=180)
            _check(r, f"envio de {nome} parte {row['parte']}")
        r = requests.delete(f"{url}/rest/v1/radar_export", params={"nome": f"eq.{nome}", "parte": f"gte.{len(rows)}"},
                            headers={**h, "Prefer": "return=minimal"}, timeout=60)
        _check(r, f"limpeza de {nome}")
        resumo[nome] = len(items)
    r = requests.post(f"{url}/rest/v1/radar_export", params={"on_conflict": "nome,parte"},
                      headers={**h, "Prefer": "resolution=merge-duplicates,return=minimal"},
                      data=json.dumps([{"nome": "meta", "parte": 0, "gerado_em": gerado, "data": meta}], ensure_ascii=False).encode(),
                      timeout=60)
    _check(r, "envio de meta")
    return resumo


# ------------------------------------------------------------------ CRM automático
def candidatos_crm(items: list[dict], score_minimo: float = 80, estagios: list[str] | None = None,
                   agora: str | None = None) -> list[dict]:
    """Oportunidades de alta aderência com vendedor BSB no território: vão para o CRM dele.
    Só nos estágios em que ainda dá para agir (estagios) e com prazo de propostas ainda valendo:
    edital em julgamento e contrato assinado chegavam tarde demais e iam quase todos para o lixo."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    # prazo do PNCP vem em hora de Brasília, sem fuso; o runner do GitHub roda em UTC
    agora = agora or datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%dT%H:%M")
    out = []
    for r in items:
        c = r.get("classificacao") or {}
        vendedor = (c.get("territorio") or {}).get("bsb")
        if not vendedor or (c.get("score") is None) or c["score"] < score_minimo:
            continue
        if c.get("so_soc"):   # SOC sem oferta TLS nunca vai para o CRM automático
            continue
        if estagios and r.get("estagio") not in estagios:
            continue
        prazo = r.get("data_encerramento_proposta")
        if prazo and str(prazo)[:16] < agora[:16]:
            continue
        out.append({"item_id": r["id"], "tipo": r.get("tipo"), "vendedor": vendedor, "snapshot": snapshot_crm(r)})
    return out


def snapshot_crm(r: dict) -> dict:
    """Retrato da oportunidade guardado no CRM (o mesmo que o site grava ao salvar)."""
    valor = (r.get("compra") or {}).get("valor") if r.get("tipo") == "ata" else (r.get("valor_estimado") or r.get("valor_homologado"))
    try:
        valor = float(valor) if valor and float(valor) > 0 else None
    except (TypeError, ValueError):
        valor = None
    return {"objeto": (r.get("objeto") or "")[:400], "orgao": (r.get("orgao") or {}).get("nome"),
            "uf": (r.get("unidade") or {}).get("uf"), "valor": valor,
            "prazo": r.get("data_encerramento_proposta") or r.get("vigencia_fim"), "estagio": r.get("estagio"),
            "pncp": (r.get("links") or {}).get("pncp"), "score": (r.get("classificacao") or {}).get("score")}


def alimentar_crm(export_dir: Path, score_minimo: float = 80, estagios: list[str] | None = None) -> dict[str, int]:
    """Coloca no CRM de cada vendedor as oportunidades 80+ do seu território que ainda não estão lá
    (as que já estão, inclusive no lixo, não são mexidas)."""
    url, h = _cfg()
    items = json.loads((Path(export_dir) / "opportunities.json").read_text(encoding="utf-8")).get("items") or []
    cand = candidatos_crm(items, score_minimo, estagios)
    if not cand:
        return {"candidatas": 0, "novas_no_crm": 0}
    r = requests.post(f"{url}/rest/v1/rpc/crm_alimentar", headers=h,
                      data=json.dumps({"p_itens": cand}, ensure_ascii=False).encode(), timeout=120)
    _check(r, "CRM automático (alta aderência)")
    return {"candidatas": len(cand), "novas_no_crm": int(r.json() or 0)}
