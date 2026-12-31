// Análise de Compras (preparar o ano-alvo): uma linha por órgão, com PCA, PDTI, PDTIC/PTIC e PETI,
// a leitura dos planos por regras (cada ponto com trecho e página) e quem já comprou SOC.
// Desenho: rascunho v2 aprovado pelo João (28/12/2026). Dados só do Supabase, atrás do login.
import { useEffect, useMemo, useState } from 'react'
import { Badge, BotaoExcel, Empty, ExtLink, Field, Highlight, inputCls, Kpi, SemDono, Select } from '../components/ui.jsx'
import { loadAnalise } from '../lib/data.js'
import { exportarAnalise } from '../lib/exportar.js'
import { fmtDate } from '../lib/format.js'
import {
  aderenciaDoOrgao, CATEGORIAS, comprouSOC, detalheDoc, estadoLeitura, filtrarOrgaos, planejaSOC, pontosGerais, resumoGeral,
  resumoPorUF, resumoPorVendedor, ROTULO_DOC, SEM_DONO, SITUACAO, TIPOS_DOC, ultimaColeta, vendedorDe, vigenciaTexto,
} from '../lib/analise.js'

const SIT_CLS = {
  encontrado: 'bg-[#defbe6] text-[#0e6027] ring-[#a7f0ba]',
  vencido: 'bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]',
  nao_localizado: 'bg-[#fff1f1] text-[#a2191f] ring-[#ffb3b8]',
  bloqueado: 'bg-[#f6f2ff] text-[#6929c4] ring-[#d4bbff]',
  nao_verificado: 'bg-field text-muted ring-line',
}
const FORCA_CLS = {
  Forte: 'bg-[#defbe6] text-[#0e6027] ring-[#a7f0ba]',
  'Média': 'bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]',
  Fraca: 'bg-field text-ink-2 ring-line',
}
const VISOES = [['vendedor', 'Por vendedor'], ['uf', 'Por território (UF)'], ['conta', 'Por conta (órgão)']]
const ABAS = [['docs', 'Documentos'], ['geral', 'Análise geral'], ['aderencia', 'Aderência TLS'], ['soc', 'Compras de SOC'], ['radar', 'No Radar']]
const FILTROS = { q: '', vendedor: '', uf: '', tipo: '', situacao: '', carteira: false, soc: false }
const PAGE = 50
const pct = (n, t) => (t ? `${Math.round((100 * n) / t)}%` : '')

export function SituacaoBadge({ d, ano }) {
  const s = d?.situacao || 'nao_verificado'
  const sit = SITUACAO[s] || SITUACAO.nao_verificado
  return <Badge className={SIT_CLS[s]} title={sit.dica ? sit.dica(ano) : undefined}>{sit.label}</Badge>
}
const NovoCiclo = ({ ano }) => (
  <Badge className="bg-white text-ink-2 ring-line" title={`O plano terminou em ${ano - 1}: o órgão deve publicar o próximo ciclo`}>
    novo ciclo esperado (1º sem/{ano})
  </Badge>
)

function Tabs({ itens, value, onChange, label }) {
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap border-b border-line">
      {itens.map(([k, l]) => (
        <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)}
          className={`-mb-px border-b-2 px-4 py-2 text-[13px] ${value === k ? 'border-brand font-medium text-ink' : 'border-transparent text-ink-2 hover:text-ink'}`}>
          {l}
        </button>
      ))}
    </div>
  )
}

export default function Analise({ data, ctx, go, onOpen }) {
  const [orgaos, setOrgaos] = useState(null)
  const [erro, setErro] = useState(null)
  const [visao, setVisao] = useState('vendedor')
  const [f, setF] = useState(FILTROS)
  const [limit, setLimit] = useState(PAGE)
  const [aberto, setAberto] = useState(null)
  const ano = Number(data.meta?.analise?.ano_alvo) || new Date().getFullYear() + 1

  useEffect(() => { loadAnalise().then(setOrgaos).catch((e) => setErro(e.message)) }, [])

  const res = useMemo(() => {
    if (!orgaos) return null
    return { geral: resumoGeral(orgaos), vend: resumoPorVendedor(orgaos), uf: resumoPorUF(orgaos), coleta: ultimaColeta(orgaos),
      vendedores: [...new Set(orgaos.map(vendedorDe))].sort((a, b) => (a === SEM_DONO) - (b === SEM_DONO) || a.localeCompare(b)),
      ufs: [...new Set(orgaos.map((o) => o.uf || '—'))].sort() }
  }, [orgaos])
  const lista = useMemo(() => (orgaos ? filtrarOrgaos(orgaos, f) : []), [orgaos, f])

  if (erro) {
    return <Empty>Não foi possível carregar a Análise de Compras ({erro}). Ela é gerada na coleta do Radar; se a coleta ainda não rodou com a versão nova, aguarde a próxima.</Empty>
  }
  if (!orgaos) return <div className="p-6 text-[14px] text-muted">Carregando a Análise de Compras…</div>
  if (!orgaos.length) return <Empty>A base da Análise de Compras ainda está vazia. Ela é gerada na próxima coleta do Radar.</Empty>

  if (aberto) {
    const o = orgaos.find((x) => x.cnpj === aberto)
    if (o) return <PaginaOrgao o={o} ano={ano} data={data} ctx={ctx} go={go} onOpen={onOpen} voltar={() => setAberto(null)} />
  }

  const set = (k) => (v) => { setF({ ...f, [k]: v }); setLimit(PAGE) }
  const abrirLista = (extra) => { setF({ ...FILTROS, ...extra }); setLimit(PAGE); setVisao('conta') }
  const g = res.geral

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[13px] text-ink-2">Preparar {ano}: planos de TI e de compras de cada órgão, com a leitura por regras e quem já comprou SOC.</p>
        <span className="text-[12px] text-muted">
          Documentos: {res.coleta ? `última coleta em ${fmtDate(res.coleta)}` : 'coleta dos planos ainda não rodou'} · Radar: {fmtDate(data.meta.gerado_em, true)}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-px bg-line md:grid-cols-5">
        <Kpi label="Órgãos" value={g.orgaos.toLocaleString('pt-BR')} hint="carteira + órgãos relevantes" />
        <Kpi label="Verificados pela coleta" value={<>{g.verificados} <small className="text-[14px] text-muted">{pct(g.verificados, g.orgaos)}</small></>}
          hint="os demais: “Não verificado”" />
        <Kpi label={`Com plano de TI vigente em ${ano}`} value={g.plano_vigente} hint="PDTI ou PDTIC/PTIC encontrado" />
        <Kpi label={`Com PCA ${ano}`} value={g.pca} hint="inclui PCA com itens de TI já no PNCP" />
        <Kpi label="Já compraram SOC" value={g.comprou_soc} hint={`${g.planeja_soc} com SOC no PCA ${ano}`}
          onClick={() => abrirLista({ soc: true })} />
      </div>
      <Tabs itens={VISOES} value={visao} onChange={setVisao} label="Visões da Análise de Compras" />

      {visao === 'vendedor' ? (
        <div className="overflow-x-auto bg-white">
          <table className="w-full text-[13px]">
            <thead><tr className="border-b border-line text-left text-[12px] text-ink-2">
              <th className="p-2">Vendedor (BSB)</th><th className="p-2">Órgãos</th><th className="p-2">Verificados</th>
              <th className="p-2">Plano vigente {ano}</th><th className="p-2">PCA {ano}</th><th className="p-2">Docs vencidos</th>
              <th className="p-2">Novo ciclo esperado</th><th className="p-2">Já compraram SOC</th></tr></thead>
            <tbody>
              {res.vend.map((v) => (
                <tr key={v.vendedor} tabIndex={0} className="cursor-pointer border-b border-line hover:bg-brand-soft"
                  onClick={() => abrirLista({ vendedor: v.vendedor })} onKeyDown={(e) => e.key === 'Enter' && abrirLista({ vendedor: v.vendedor })}>
                  <td className="p-2">{v.vendedor === SEM_DONO ? <SemDono /> : v.vendedor}</td>
                  <td className="num p-2">{v.orgaos}{v.via_uf ? <span className="text-muted"> ({v.via_uf} via UF)</span> : null}</td>
                  <td className="num p-2">{v.verificados}</td><td className="num p-2">{v.plano_vigente}</td><td className="num p-2">{v.pca}</td>
                  <td className="num p-2">{v.docs_vencidos}</td><td className="num p-2">{v.novo_ciclo}</td><td className="num p-2">{v.comprou_soc}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="p-2 text-[11px] text-muted">Clique numa linha para ver a lista já filtrada. “via UF” = órgão sem conta na carteira, atribuído ao vendedor dono da UF.</p>
        </div>
      ) : null}

      {visao === 'uf' ? (
        <div className="overflow-x-auto bg-white">
          <table className="w-full text-[13px]">
            <thead><tr className="border-b border-line text-left text-[12px] text-ink-2">
              <th className="p-2">UF</th><th className="p-2">Vendedor (mais órgãos)</th><th className="p-2">Outros vendedores na UF</th>
              <th className="p-2">Órgãos</th><th className="p-2">Plano vigente {ano}</th><th className="p-2">PCA {ano}</th><th className="p-2">Já compraram SOC</th></tr></thead>
            <tbody>
              {res.uf.map((u) => (
                <tr key={u.uf} tabIndex={0} className="cursor-pointer border-b border-line hover:bg-brand-soft"
                  onClick={() => abrirLista({ uf: u.uf })} onKeyDown={(e) => e.key === 'Enter' && abrirLista({ uf: u.uf })}>
                  <td className="p-2">{u.uf === '—' ? <span className="text-muted">UF desconhecida</span> : u.uf}</td>
                  <td className="p-2">{u.vendedor === SEM_DONO ? <SemDono /> : u.vendedor}</td>
                  <td className="p-2 text-muted">{u.outros.length ? u.outros.map((x) => `${x.vendedor} (${x.orgaos})`).join(', ') : '—'}</td>
                  <td className="num p-2">{u.orgaos}</td><td className="num p-2">{u.plano_vigente}</td><td className="num p-2">{u.pca}</td><td className="num p-2">{u.comprou_soc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {visao === 'conta' ? (
        <>
          <div className="grid grid-cols-2 gap-3 bg-white p-4 md:grid-cols-4 lg:grid-cols-6">
            <Field label="Órgão ou CNPJ" className="col-span-2"><input type="search" value={f.q} onChange={(e) => set('q')(e.target.value)} className={inputCls} /></Field>
            <Field label="Vendedor"><Select value={f.vendedor} onChange={set('vendedor')} options={res.vendedores} /></Field>
            <Field label="UF"><Select value={f.uf} onChange={set('uf')} placeholder="Todas" options={res.ufs.map((u) => ({ value: u, label: u === '—' ? 'UF desconhecida' : u }))} /></Field>
            <Field label="Documento"><Select value={f.tipo} onChange={set('tipo')} options={TIPOS_DOC.map((t) => ({ value: t, label: ROTULO_DOC[t] }))} /></Field>
            <Field label="Situação"><Select value={f.situacao} onChange={set('situacao')} placeholder="Qualquer"
              options={Object.entries(SITUACAO).map(([value, s]) => ({ value, label: s.label }))} /></Field>
            <div className="col-span-2 flex flex-wrap items-center gap-4 text-[13px] text-ink-2 md:col-span-4 lg:col-span-6">
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.carteira} onChange={(e) => set('carteira')(e.target.checked)} /> Só órgãos da carteira</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={f.soc} onChange={(e) => set('soc')(e.target.checked)} /> Já comprou SOC ou tem SOC no PCA {ano}</label>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
            <div role="status" aria-label="Órgãos na lista" className="text-ink-2"><strong className="num">{lista.length.toLocaleString('pt-BR')}</strong> órgão(s)
              <button className="ml-3 text-brand hover:underline" onClick={() => setF(FILTROS)}>limpar filtros</button></div>
            <BotaoExcel n={lista.length} onClick={() => exportarAnalise(lista)} />
          </div>
          {lista.length === 0 ? <Empty>Nenhum órgão com esses filtros.</Empty> : (
            <div className="overflow-x-auto bg-white">
              <table className="w-full text-[13px]">
                <thead><tr className="border-b border-line text-left text-[12px] text-ink-2">
                  <th className="p-2">Órgão</th>{TIPOS_DOC.map((t) => <th key={t} className="p-2">{ROTULO_DOC[t]}</th>)}<th className="p-2">Última coleta</th></tr></thead>
                <tbody>
                  {lista.slice(0, limit).map((o) => <LinhaOrgao key={o.cnpj} o={o} ano={ano} abrir={() => setAberto(o.cnpj)} />)}
                </tbody>
              </table>
              {lista.length > limit ? (
                <button className="w-full p-3 text-[13px] text-brand hover:bg-brand-soft" onClick={() => setLimit(limit + PAGE)}>
                  Mostrar mais ({(lista.length - limit).toLocaleString('pt-BR')} restantes)</button>
              ) : null}
            </div>
          )}
          <Legenda ano={ano} />
        </>
      ) : null}
    </div>
  )
}

function LinhaOrgao({ o, ano, abrir }) {
  const coleta = TIPOS_DOC.map((t) => (o.docs?.[t]?.coletado_em || '').slice(0, 10)).filter(Boolean).sort().pop()
  return (
    <tr className="border-b border-line align-top hover:bg-[#f4f4f4]">
      <td className="p-2">
        <button className="text-left font-medium text-brand hover:underline" onClick={abrir}>{o.nome}</button>
        <div className="mt-0.5 flex flex-wrap items-center gap-1 text-[12px] text-muted">
          <span>{o.uf || 'UF desconhecida'} ·</span>
          {o.vendedor ? <span>{o.vendedor}</span> : <SemDono />}
          {o.via === 'uf' ? <Badge className="bg-white text-[#00539a] ring-[#82cfff]">via UF</Badge> : null}
          {comprouSOC(o) ? <Badge className="bg-brand text-white ring-brand" title={`${o.soc.compras} compra(s) de SOC na base histórica`}>Já comprou SOC</Badge> : null}
          {!comprouSOC(o) && planejaSOC(o) ? <Badge className="bg-white text-brand-dark ring-[#a6c8ff]">SOC no PCA {ano}</Badge> : null}
        </div>
      </td>
      {TIPOS_DOC.map((t) => {
        const d = o.docs?.[t]
        return (
          <td key={t} className="p-2">
            <SituacaoBadge d={d} ano={ano} />
            <div className="mt-0.5 text-[12px] text-muted">{detalheDoc(t, d, ano)}</div>
            {d?.novo_ciclo_esperado ? <div className="mt-0.5"><NovoCiclo ano={ano} /></div> : null}
          </td>
        )
      })}
      <td className="p-2 text-[12px]">{coleta ? fmtDate(coleta) : <span className="text-muted">ainda não coletado</span>}</td>
    </tr>
  )
}

function Legenda({ ano }) {
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted">
      {Object.entries(SITUACAO).map(([k, s]) => (
        <span key={k} className="flex items-center gap-1"><Badge className={SIT_CLS[k]}>{s.label}</Badge>
          {k === 'encontrado' ? `vigência cobre ${ano} (ou “a conferir” quando o período não está no título nem na capa)` : s.dica(ano)}</span>
      ))}
    </p>
  )
}

// ------------------------------------------------------------------ página do órgão
function PaginaOrgao({ o, ano, data, ctx, go, onOpen, voltar }) {
  const [aba, setAba] = useState('docs')
  useEffect(() => { window.scrollTo(0, 0) }, [])
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <button className="text-brand hover:underline" onClick={voltar}>← Voltar à lista</button>
        <span className="text-muted">·</span>
        <strong className="text-[16px] font-medium">{o.nome}</strong>
        <span className="text-muted">{o.uf || 'UF desconhecida'} ·</span>
        {o.vendedor ? <span>{o.vendedor}{o.via === 'uf' ? ' (via UF)' : ''}</span> : <SemDono />}
        <span className="font-mono text-[11px] text-muted">CNPJ {o.cnpj}</span>
      </div>
      <Tabs itens={ABAS} value={aba} onChange={setAba} label="Seções do órgão" />
      {aba === 'docs' ? <AbaDocumentos o={o} ano={ano} go={go} /> : null}
      {aba === 'geral' ? <AbaGeral o={o} ano={ano} /> : null}
      {aba === 'aderencia' ? <AbaAderencia o={o} /> : null}
      {aba === 'soc' ? <AbaSOC o={o} ano={ano} data={data} onOpen={onOpen} /> : null}
      {aba === 'radar' ? <AbaRadar o={o} ano={ano} go={go} ctx={ctx} /> : null}
    </div>
  )
}

function OrigemDoc({ t, d }) {
  const s = d?.situacao || 'nao_verificado'
  if (s === 'nao_verificado') return <span className="text-muted">Órgão ainda fora da rodada de coleta.</span>
  if (s === 'nao_localizado') {
    return <span className="text-muted">A coleta procurou{d.coletado_em ? ` em ${fmtDate(d.coletado_em)}` : ''} e não encontrou. Nada foi inventado.
      {d.url_indice ? <> Página consultada: <ExtLink href={d.url_indice} className="text-brand hover:underline">abrir ↗</ExtLink></> : null}</span>
  }
  if (s === 'bloqueado') {
    return <span className="text-muted">O site do órgão recusa coleta automática{d.observacao ? ` (${d.observacao})` : ''}. Não contornamos; o link pode ser cadastrado manualmente.</span>
  }
  if (t === 'PCA' && d.origem === 'pncp') {
    return <span>Itens de TI coletados do PNCP ({d.itens_ti_coletados || 0})</span>
  }
  return (
    <span className="flex flex-col">
      {d.url ? <ExtLink href={d.url} className="text-brand hover:underline">Link oficial ↗</ExtLink> : <span className="text-muted">sem link</span>}
      {d.titulo ? <span className="text-[12px] text-ink-2">{d.titulo}</span> : null}
      <span className="text-[11px] text-muted">
        {d.origem === 'manual' ? `cadastrado manualmente${d.cadastrado_em ? ` em ${fmtDate(d.cadastrado_em)}` : ''}` : d.coletado_em ? `coletado em ${fmtDate(d.coletado_em)}` : ''}
      </span>
    </span>
  )
}

const FONTE_VIG = { titulo: 'vigência lida do título', capa: 'vigência lida da capa', manual: 'vigência do cadastro manual' }

function AbaDocumentos({ o, ano, go }) {
  return (
    <div className="overflow-x-auto bg-white">
      <table className="w-full text-[13px]">
        <thead><tr className="border-b border-line text-left text-[12px] text-ink-2">
          <th className="p-2">Documento</th><th className="p-2">Situação / vigência</th><th className="p-2">Origem</th><th className="p-2" /></tr></thead>
        <tbody>
          {TIPOS_DOC.map((t) => {
            const d = o.docs?.[t] || { situacao: 'nao_verificado' }
            const temDoc = ['encontrado', 'vencido'].includes(d.situacao)
            return (
              <tr key={t} className="border-b border-line align-top">
                <td className="p-2 font-medium">{t === 'PCA' ? `PCA ${ano}` : ROTULO_DOC[t]}</td>
                <td className="p-2">
                  <span className="flex flex-wrap items-center gap-1.5"><SituacaoBadge d={d} ano={ano} />{temDoc ? <span>{vigenciaTexto(d)}</span> : null}</span>
                  {temDoc && d.vigencia_fonte ? <div className="text-[11px] text-muted">{FONTE_VIG[d.vigencia_fonte] || `vigência: ${d.vigencia_fonte}`}</div> : null}
                  {d.novo_ciclo_esperado ? <div className="mt-1"><NovoCiclo ano={ano} /></div> : null}
                </td>
                <td className="p-2"><OrigemDoc t={t} d={d} /></td>
                <td className="p-2 text-right">
                  {t === 'PCA' && (o.no_radar?.pca_itens || d.origem === 'pncp') ? (
                    <button className="h-8 px-3 text-[13px] text-brand ring-1 ring-brand hover:bg-brand-soft"
                      onClick={() => go('oportunidades', { orgao: o.nome, tipo: 'pca' })}>Ver itens no Radar</button>
                  ) : null}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Trecho({ p, children }) {
  return (
    <div className="border-l-2 border-line bg-[#f4f4f4] px-3 py-2">
      <p className="text-[13px] leading-5">“…<Highlight text={p.trecho} terms={p.termos} />…”</p>
      <p className="mt-1 text-[11px] text-muted">
        {p.doc} · p. {p.pagina}
        {p.link ? <> · <ExtLink href={p.link} className="text-brand hover:underline">abrir no documento ↗</ExtLink></> : null}
        {children}
      </p>
    </div>
  )
}

const ESTADO_LEITURA = {
  sem_plano: 'Nenhum PDTI, PDTIC/PTIC ou PETI encontrado para este órgão: não há plano para ler.',
  pendente: 'Documento coletado; análise ainda não gerada (a leitura roda na coleta semanal dos planos).',
  sem_texto: 'O PDF do plano não tem texto (documento escaneado). Sem OCR, não há o que ler: confira o documento.',
  erro: 'A leitura do plano falhou na última coleta. Confira o documento pelo link oficial.',
}

function AbaGeral({ o, ano }) {
  const estado = estadoLeitura(o)
  if (estado !== 'ok') return <Empty><Badge>{estado === 'pendente' ? 'Análise pendente' : 'Sem análise'}</Badge><p className="mt-2">{ESTADO_LEITURA[estado]}</p></Empty>
  const g = pontosGerais(o)
  const fontes = [...new Set(Object.values(g).flat().map((p) => ROTULO_DOC[p.tipo]))]
  return (
    <div className="bg-white p-4">
      <h3 className="mb-3 flex flex-wrap items-center gap-2 text-[15px] font-medium">Análise geral · {ano}
        <Badge>gerada por regras a partir {fontes.length ? `de ${fontes.join(' e ')}` : 'dos planos'} · confira no documento</Badge></h3>
      <div className="grid gap-4 md:grid-cols-2">
        {CATEGORIAS.map((c) => {
          const pts = g[c.key] || []
          const rot = typeof c.label === 'function' ? c.label(ano) : c.label
          return (
            <section key={c.key} aria-label={rot} className="flex flex-col gap-2">
              <h4 className="text-[13px] font-semibold">{rot}</h4>
              {pts.length ? pts.map((p, i) => (
                <Trecho key={i} p={p}>{c.key === 'orcamento' ? ' · valor como está escrito no documento, sem cálculo' : null}</Trecho>
              )) : <p className="text-[12px] text-muted">Nenhum trecho encontrado pelas regras.</p>}
            </section>
          )
        })}
      </div>
      <p className="mt-3 text-[11px] text-muted">Cada ponto mostra o trecho do documento, com o termo que a regra encontrou destacado, o documento e a página. Sem trecho, o ponto não aparece.</p>
    </div>
  )
}

function AbaAderencia({ o }) {
  const estado = estadoLeitura(o)
  if (estado !== 'ok') return <Empty><Badge>{estado === 'pendente' ? 'Análise pendente' : 'Sem análise'}</Badge><p className="mt-2">{ESTADO_LEITURA[estado]}</p></Empty>
  const ader = aderenciaDoOrgao(o)
  if (ader === null) return <Empty>Os planos foram lidos sem a base de ofertas TLS: a aderência sai na próxima leitura.</Empty>
  if (!ader.length) return <Empty><Badge>Sem aderência</Badge><p className="mt-2">Nenhum trecho dos planos casa com o portfólio TLS. Não é erro.</p></Empty>
  return (
    <div className="overflow-x-auto bg-white">
      <table className="w-full text-[13px]">
        <thead><tr className="border-b border-line text-left text-[12px] text-ink-2">
          <th className="p-2">Oferta TLS</th><th className="p-2">Força</th><th className="p-2">Trecho que justifica (termo que casou destacado)</th></tr></thead>
        <tbody>
          {ader.map((a) => (
            <tr key={`${a.tipo}:${a.id}`} className="border-b border-line align-top">
              <td className="p-2 font-medium">{a.nome}{a.tipo === 'familia' ? <div className="text-[11px] font-normal text-muted">família (nenhuma oferta casou)</div> : null}</td>
              <td className="p-2"><Badge className={FORCA_CLS[a.forca]}>{a.forca}</Badge></td>
              <td className="flex flex-col gap-2 p-2">
                {a.trechos.slice(0, 3).map((t, i) => (
                  <Trecho key={i} p={t}>{t.possivel_falso_positivo ? ' · possível falso positivo' : null}</Trecho>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="p-2 text-[11px] text-muted">Forte = termo exato da oferta; Média = marca ou serviço relacionado; Fraca = só a família. Mesma lógica do “casou” do Radar. Fica só atrás do login.</p>
    </div>
  )
}

const TIPO_REG = { contratacao: 'Contratação', ata: 'Ata', contrato: 'Contrato', pca: 'PCA' }

function AbaSOC({ o, ano, data, onOpen }) {
  const s = o.soc || {}
  const porId = useMemo(() => new Map([...data.items, ...data.atas].map((r) => [r.id, r])), [data])
  if (!s.compras && !s.pca_ano_alvo) {
    return <Empty>Nenhuma compra de SOC deste órgão na base do Radar. A base cobre o que o Radar já coletou do PNCP; compras antigas podem não estar nela.</Empty>
  }
  return (
    <div className="flex flex-col gap-3 bg-white p-4">
      <p className="text-[13px]">
        <strong className="num">{s.compras || 0}</strong> compra(s) de SOC na base histórica{s.ultima ? <>, a última em <strong>{fmtDate(s.ultima)}</strong></> : null}
        {' · '}<strong className="num">{s.pca_ano_alvo || 0}</strong> item(ns) de SOC no PCA {ano}.
      </p>
      {(s.evidencias || []).map((e) => {
        const r = porId.get(e.id)
        return (
          <div key={e.id} className="border-l-2 border-brand bg-[#f4f4f4] px-3 py-2">
            <p className="text-[12px] text-ink-2">{TIPO_REG[e.tipo] || e.tipo} · {e.data ? fmtDate(e.data) : 'sem data'}
              {r ? <> · <button className="text-brand hover:underline" onClick={() => onOpen(r)}>abrir no Radar</button></> : null}
              {e.link ? <> · <ExtLink href={e.link} className="text-brand hover:underline">PNCP ↗</ExtLink></> : null}</p>
            {e.objeto ? <p className="mt-0.5 text-[13px]">{e.objeto}</p> : null}
            <p className="mt-1 text-[12px] text-ink-2">Por que é SOC: “…<Highlight text={e.trecho} terms={e.termos} />…”</p>
          </div>
        )
      })}
      {s.compras > (s.evidencias || []).length ? <p className="text-[11px] text-muted">Mostrando as {(s.evidencias || []).length} mais recentes.</p> : null}
    </div>
  )
}

function AbaRadar({ o, ano, go }) {
  const n = o.no_radar || {}
  const linha = (rot, v, acao) => (
    <div className="flex items-center justify-between border-b border-line py-2 text-[13px]">
      <span>{rot}: <strong className="num">{v || 0}</strong></span>
      {v ? <button className="text-brand hover:underline" onClick={acao}>ver no Radar</button> : null}
    </div>
  )
  return (
    <div className="bg-white p-4">
      {linha(`Itens de PCA ${ano} no Radar`, n.pca_itens, () => go('oportunidades', { orgao: o.nome, tipo: 'pca' }))}
      {linha('Oportunidades abertas', n.oportunidades_abertas, () => go('oportunidades', { orgao: o.nome, tipo: 'contratacao' }))}
      {linha('Atas vigentes', n.atas_vigentes, () => go('atas', { orgao: o.nome }))}
      <p className="mt-2 text-[11px] text-muted">Conta só o que o Radar publica (portfólio TLS, sem vencidos). O CRM mostra a cada pessoa o que ela já vê.</p>
    </div>
  )
}
