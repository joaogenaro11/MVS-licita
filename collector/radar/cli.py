"""Linha de comando do Radar TLS.

  python -m radar probe                  # diagnóstico das fontes (consultas reais pequenas)
  python -m radar update --data-dir ../data [--budget-min 60]
                                         # coleta incremental + avanço da carga histórica
  python -m radar reclassify --data-dir ../data
                                         # reaplica o classificador (após editar config/)
  python -m radar reprocessar --data-dir ../data
                                         # reaplica a base de ofertas e imprime o relatório
  python -m radar export --data-dir ../data --out ../export
                                         # gera os JSON consumidos pelo site (contêm a classificação)
  python -m radar publicar --dir ../export
                                         # envia o export para o Supabase (acesso só com login)
  python -m radar sample --days 3        # coleta real limitada, imprime as melhores oportunidades
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "config"


def _config(config_dir: Path) -> dict:
    import yaml
    p = Path(config_dir) / "fontes.yml"
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="radar")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe", help="diagnóstico das fontes")
    p.add_argument("--days", type=int, default=2)
    p.add_argument("--pca", action="store_true", help="apenas diagnóstico do PCA")

    u = sub.add_parser("update", help="coleta incremental e histórica")
    u.add_argument("--data-dir", type=Path, required=True)
    u.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    u.add_argument("--budget-min", type=float, default=None, help="tempo máximo de coleta (minutos)")
    u.add_argument("--no-backfill", action="store_true")

    r = sub.add_parser("reclassify", help="reaplica classificação sobre os dados existentes")
    r.add_argument("--data-dir", type=Path, required=True)
    r.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)

    rp = sub.add_parser("reprocessar", help="reaplica a base de ofertas e imprime o relatório")
    rp.add_argument("--data-dir", type=Path, required=True)
    rp.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    rp.add_argument("--exemplos", type=int, default=10)
    rp.add_argument("--nao-salvar", action="store_true")

    pb = sub.add_parser("publicar", help="envia o export para o Supabase (SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY)")
    pb.add_argument("--dir", type=Path, required=True)

    pl = sub.add_parser("planos", help="coleta dos planos de TI (PDTI/PDTIC/PETI); sem --gravar só valida e relata")
    pl.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    pl.add_argument("--gravar", action="store_true", help="grava em planos_ti_docs (Supabase, chave de serviço)")

    lp = sub.add_parser("ler-plano", help="lê um PDTI/PDTIC/PETI (PDF local) por regras e imprime a análise")
    lp.add_argument("arquivo", nargs="?", type=Path)
    lp.add_argument("--url", help="baixa o PDF com a coleta leve (robots.txt, User-Agent, para no bloqueio)")
    lp.add_argument("--resumo", action="store_true", help="só contagens e os 2 primeiros trechos de cada parte")
    lp.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    lp.add_argument("--ano", type=int, default=None, help="ano-alvo (padrão: analise_compras.ano_alvo)")
    lp.add_argument("--sem-aderencia", action="store_true", help="não usa a base de ofertas")

    sh = sub.add_parser("soc-historico", help="recupera contratações só-SOC antigas (Compras.gov.br dados abertos)")
    sh.add_argument("--data-dir", type=Path, required=True)
    sh.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    sh.add_argument("--meses", type=int, default=12)
    sh.add_argument("--max-chamadas", type=int, default=None)
    sh.add_argument("--gravar", action="store_true", help="busca as novas no PNCP e grava na base (sem: só conta)")

    e = sub.add_parser("export", help="gera os arquivos lidos pelo site")
    e.add_argument("--data-dir", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)

    s = sub.add_parser("sample", help="coleta real limitada e imprime ranking (não grava)")
    s.add_argument("--days", type=int, default=3)
    s.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    s.add_argument("--max-pages", type=int, default=20)
    s.add_argument("--top", type=int, default=40)
    s.add_argument("--out", type=Path, default=None, help="grava a amostra em JSON (para inspeção)")

    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "probe":
        from .probe import run
        return run(days=args.days, only_pca=args.pca)
    if args.cmd == "update":
        from .pipeline import run_update
        return run_update(args.data_dir, args.config_dir, budget_min=args.budget_min,
                          backfill=not args.no_backfill)
    if args.cmd == "reclassify":
        from .pipeline import run_reclassify
        return run_reclassify(args.data_dir, args.config_dir)
    if args.cmd == "reprocessar":
        import json
        from .pipeline import run_reprocess
        print(json.dumps(run_reprocess(args.data_dir, args.config_dir, exemplos=args.exemplos,
                                       salvar=not args.nao_salvar), ensure_ascii=False, indent=1))
        return 0
    if args.cmd == "publicar":
        from .supa import alimentar_crm, publicar_export
        print(publicar_export(args.dir))
        # CRM automático: falha aqui não desfaz a publicação (os dados já estão no ar)
        crm = (_config(DEFAULT_CONFIG).get("crm_automatico") or {})
        if crm.get("ativo", True):
            try:
                print(alimentar_crm(args.dir, float(crm.get("score_minimo", 80)), crm.get("estagios")))
            except Exception as exc:  # noqa: BLE001
                logging.getLogger("radar").warning("CRM automático não atualizado: %s", exc)
        return 0
    if args.cmd == "planos":
        import os
        from .planos import Educado, carregar_config, coletar, copiar_para_storage, gravar, resumo_markdown
        cfg = carregar_config(args.config_dir)
        c = cfg.get("coleta") or {}
        http = Educado(user_agent=c.get("user_agent") or "RadarTLS-research/1.0", pausa_s=float(c.get("pausa_s", 4)),
                       timeout_s=float(c.get("timeout_s", 30)))
        bucket = os.environ.get("RADAR_PLANOS_BUCKET", "").strip()
        copiar = copiar_para_storage(bucket, float(c.get("max_mb", 25))) if (args.gravar and bucket) else None
        linhas, rel = coletar(cfg, http, copiar=copiar, so_confirmadas=args.gravar)
        md = resumo_markdown(rel)
        print(md)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write("## Planos de TI\n\n" + ("Gravando em planos_ti_docs.\n\n" if args.gravar else
                         "Só validação: nada foi gravado.\n\n") + md + "\n")
        if args.gravar:
            print(gravar(linhas))
            # leitura por regras dos planos encontrados (resultado comercial: só no Supabase, nunca no log)
            from .leitura import carregar_regras, ler_documentos
            from .ofertas import BaseOfertas
            from .planos import baixar
            from .supa import fetch_planos_analises, fetch_planos_docs, gravar_planos_analises
            ano = int((_config(args.config_dir).get("analise_compras") or {}).get("ano_alvo", 2027))
            lidas, rel_l = ler_documentos(
                fetch_planos_docs(), lambda u: baixar(http, u, float(c.get("max_mb", 25))),
                carregar_regras(args.config_dir), ano, BaseOfertas.load(),
                fetch_planos_analises("orgao_cnpj,tipo,doc_url,ano_alvo,regras_versao,ofertas_versao,erro"))
            print("\n".join(rel_l))   # só órgão, tipo e contagens
            print({"analises_gravadas": gravar_planos_analises(lidas)})
        else:
            print({"linhas_que_seriam_gravadas": len(linhas)})
        return 0
    if args.cmd == "ler-plano":
        import json as _json
        from .leitura import analisar_paginas, carregar_regras, paginas_do_pdf
        from .ofertas import BaseOfertas
        ano = args.ano or int((_config(args.config_dir).get("analise_compras") or {}).get("ano_alvo", 2027))
        base = None if args.sem_aderencia else BaseOfertas.load()
        if args.url:
            from .planos import Educado, baixar, carregar_config
            c = carregar_config(args.config_dir).get("coleta") or {}
            http = Educado(user_agent=c.get("user_agent") or "RadarTLS-research/1.0", pausa_s=float(c.get("pausa_s", 4)),
                           timeout_s=float(c.get("timeout_s", 30)))
            dados = baixar(http, args.url, float(c.get("max_mb", 25)))
        elif args.arquivo:
            dados = args.arquivo.read_bytes()
        else:
            ap.error("informe o arquivo ou --url")
        res = analisar_paginas(paginas_do_pdf(dados), carregar_regras(args.config_dir), ano, base)
        if args.resumo:
            res = {"paginas": res["paginas"], "paginas_com_texto": res["paginas_com_texto"],
                   "geral": {k: {"pontos": len(v), "exemplos": v[:2]} for k, v in res["geral"].items()},
                   "aderencia": None if res["aderencia"] is None else len(res["aderencia"])}
        # saída local (pode conter aderência, que é comercial): no CI só roda com --sem-aderencia
        print(_json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "soc-historico":
        import json as _json
        import os
        from .pipeline import run_soc_historico
        rel = run_soc_historico(args.data_dir, args.config_dir, meses=args.meses, gravar=args.gravar,
                                max_chamadas=args.max_chamadas)
        # só contagens: quais contratações são SOC é classificação (privada), não vai ao log público
        print(_json.dumps(rel, ensure_ascii=False, indent=2))
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write("## Histórico de SOC (Compras.gov.br)\n\n```json\n" + _json.dumps(rel, ensure_ascii=False, indent=2)
                         + "\n```\n")
        return 0 if not rel.get("interrompido") or rel.get("confirmados_soc") else 1
    if args.cmd == "export":
        from .pipeline import export_site
        print(export_site(args.data_dir, args.out, args.config_dir))
        return 0
    if args.cmd == "sample":
        from .pipeline import run_sample
        return run_sample(args.config_dir, days=args.days, max_pages=args.max_pages, top=args.top, out=args.out)
    return 2


if __name__ == "__main__":
    sys.exit(main())
