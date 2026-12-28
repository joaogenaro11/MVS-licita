-- Radar TLS · Análise de Compras: documentos de planejamento de TI por órgão (PCA, PDTI, PDTIC/PTIC, PETI).
-- Aplicado em produção em 28/12/2026 (PR 1 da Análise de Compras), com a tabela vazia.
--
-- Uma linha por órgão (CNPJ) e tipo de documento: a versão vigente. A coleta semanal (PR 2) grava pela chave de
-- serviço; o administrador pode cadastrar um link à mão (origem = 'manual'). Os documentos são públicos, mas a
-- tabela fica atrás do login, junto com o resto da Análise de Compras.
--
-- Situação gravada: 'encontrado', 'nao_localizado' (a coleta procurou e não achou) ou 'bloqueado' (o site recusou
-- a coleta: captcha, 403 ou robots.txt; a coleta não contorna e o órgão vira manual).
-- "Vencido" não é gravado: é calculado (vigencia_fim antes do ano-alvo). Órgão sem linha = "não verificado".

create table if not exists public.planos_ti_docs (
  id              bigint generated always as identity primary key,
  orgao_cnpj      text not null check (orgao_cnpj ~ '^[0-9]{14}$'),
  tipo            text not null check (tipo in ('PCA', 'PDTI', 'PDTIC', 'PETI')),  -- PDTIC inclui PTIC
  situacao        text not null check (situacao in ('encontrado', 'nao_localizado', 'bloqueado')),
  titulo          text check (char_length(titulo) <= 300),
  vigencia_inicio smallint check (vigencia_inicio between 2000 and 2100),
  vigencia_fim    smallint check (vigencia_fim between 2000 and 2100),
  vigencia_fonte  text check (vigencia_fonte in ('titulo', 'capa', 'manual')),     -- nula = "vigência a conferir"
  url_oficial     text check (url_oficial ~* '^https?://' and char_length(url_oficial) <= 1000),
  url_indice      text check (url_indice ~* '^https?://' and char_length(url_indice) <= 1000),
  coletado_em     timestamptz,
  origem          text not null default 'coleta' check (origem in ('coleta', 'manual')),
  cadastrado_por  uuid references auth.users (id) on delete set null,
  cadastrado_em   timestamptz,
  copia_path      text check (char_length(copia_path) <= 300),   -- Storage privado (PR 2)
  copia_sha256    text check (copia_sha256 ~ '^[0-9a-f]{64}$'),
  copia_em        timestamptz,
  observacao      text check (char_length(observacao) <= 500),
  atualizado_em   timestamptz not null default now(),
  unique (orgao_cnpj, tipo),
  check (vigencia_inicio is null or vigencia_fim is null or vigencia_inicio <= vigencia_fim),
  check (situacao <> 'encontrado' or url_oficial is not null)
);

alter table public.planos_ti_docs enable row level security;
revoke all on public.planos_ti_docs from anon;

-- leitura: quem pode usar o Radar
drop policy if exists planos_ti_le on public.planos_ti_docs;
create policy planos_ti_le on public.planos_ti_docs for select to authenticated using (private.is_allowed());

-- escrita pelo site: só administrador, só cadastro manual, assinado por quem cadastrou
drop policy if exists planos_ti_admin_insere on public.planos_ti_docs;
create policy planos_ti_admin_insere on public.planos_ti_docs for insert to authenticated
  with check (private.is_admin() and origem = 'manual' and cadastrado_por = (select auth.uid()));
drop policy if exists planos_ti_admin_altera on public.planos_ti_docs;
create policy planos_ti_admin_altera on public.planos_ti_docs for update to authenticated
  using (private.is_admin())
  with check (private.is_admin() and origem = 'manual' and cadastrado_por = (select auth.uid()));
drop policy if exists planos_ti_admin_apaga on public.planos_ti_docs;
create policy planos_ti_admin_apaga on public.planos_ti_docs for delete to authenticated using (private.is_admin());
-- a coleta (chave de serviço) ignora o RLS.

create or replace function private.tg_planos_ti_atualizado() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.atualizado_em := now();
  return new;
end $$;
drop trigger if exists planos_ti_atualizado on public.planos_ti_docs;
create trigger planos_ti_atualizado before update on public.planos_ti_docs
  for each row execute function private.tg_planos_ti_atualizado();
