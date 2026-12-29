-- Radar TLS · Análise de Compras (PR 3): resultado da leitura por regras de cada plano de TI.
-- Decisão do João (29/12/2026): tabela nova, separada de planos_ti_docs. Aplicada em produção em 29/12/2026, vazia.
--
-- Uma linha por órgão (CNPJ) e tipo de documento, ligada ao documento lido (url + sha256 do arquivo).
-- Conteúdo COMERCIAL (aderência às ofertas TLS): só o robô grava (chave de serviço, que ignora o RLS);
-- quem usa o Radar só lê, com login. Nada disto vai para o repositório nem para a branch data.
--
-- geral:     {prioridade|iniciativa|orcamento|prazo: [{trecho, pagina, termos, valor?}]}
-- aderencia: [{tipo: oferta|familia, id, nome, familia, forca: Forte|Média|Fraca,
--              trechos: [{trecho, pagina, forca, termos, possivel_falso_positivo?}]}]
-- Todo ponto tem trecho literal e página. metodo é sempre 'regras' (sem IA).

create table if not exists public.planos_ti_analises (
  id                bigint generated always as identity primary key,
  orgao_cnpj        text not null check (orgao_cnpj ~ '^[0-9]{14}$'),
  tipo              text not null check (tipo in ('PDTI', 'PDTIC', 'PETI')),
  doc_url           text not null check (doc_url ~* '^https?://' and char_length(doc_url) <= 1000),
  doc_sha256        text check (doc_sha256 ~ '^[0-9a-f]{64}$'),
  ano_alvo          smallint not null check (ano_alvo between 2000 and 2100),
  metodo            text not null default 'regras' check (metodo = 'regras'),
  regras_versao     text check (char_length(regras_versao) <= 64),
  ofertas_versao    text check (char_length(ofertas_versao) <= 64),
  paginas           integer check (paginas >= 0),
  paginas_com_texto integer check (paginas_com_texto >= 0),
  sem_texto         boolean not null default false,
  geral             jsonb not null default '{}'::jsonb check (pg_column_size(geral) <= 400000),
  aderencia         jsonb check (pg_column_size(aderencia) <= 400000),
  erro              text check (char_length(erro) <= 500),           -- leitura falhou: sem pontos
  analisado_em      timestamptz not null default now(),
  unique (orgao_cnpj, tipo)
);

alter table public.planos_ti_analises enable row level security;
revoke all on public.planos_ti_analises from anon;
-- só leitura para quem tem login (inclui tirar TRUNCATE/TRIGGER/REFERENCES, que o padrão do Supabase concede
-- e o RLS não cobre)
revoke all on public.planos_ti_analises from authenticated;
grant select on public.planos_ti_analises to authenticated;

-- leitura: quem pode usar o Radar. Sem política de escrita: pelo site ninguém grava.
drop policy if exists planos_ti_analises_le on public.planos_ti_analises;
create policy planos_ti_analises_le on public.planos_ti_analises for select to authenticated
  using (private.is_allowed());
