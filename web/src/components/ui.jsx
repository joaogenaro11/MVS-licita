import { useState } from 'react'
import { fmtDate, money } from '../lib/format.js'
import { portfolioLabel, socBadgeKind } from '../lib/filters.js'
import { highlightParts } from '../lib/highlight.js'

export const ADESAO = {
  potencial_verificar: { label: 'Potencial de adesão a verificar', cls: 'bg-[#f6f2ff] text-[#6929c4] ring-[#d4bbff]' },
  restricao_identificada: { label: 'Restrição de adesão identificada', cls: 'bg-[#fff1f1] text-[#a2191f] ring-[#ffb3b8]' },
  nao_determinada: { label: 'Adesão não determinada', cls: 'bg-field text-ink-2 ring-line' },
  encerrada: { label: 'Ata encerrada/vencida', cls: 'bg-field text-muted ring-line' },
}

export const VIGENCIA = {
  vigente: { label: 'Vigente', cls: 'bg-[#defbe6] text-[#0e6027] ring-[#a7f0ba]' },
  vence_em_breve: { label: 'Vence em breve', cls: 'bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]' },
  encerrada: { label: 'Encerrada', cls: 'bg-field text-muted ring-line' },
  cancelada: { label: 'Cancelada', cls: 'bg-[#fff1f1] text-[#a2191f] ring-[#ffb3b8]' },
  inconsistente: { label: 'Vigência a conferir', cls: 'bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]' },
  sem_data: { label: 'Vigência não informada', cls: 'bg-field text-muted ring-line' },
}

export const TIPO = { contratacao: 'Contratação', pca: 'PCA', contrato: 'Contrato', ata: 'Ata' }

const PORTFOLIO_CLS = {
  'Logo IBM': 'bg-[#0f62fe] text-white ring-[#0f62fe]',
  MVS: 'bg-[#6929c4] text-white ring-[#6929c4]',
  'Logo IBM + MVS': 'bg-[#002d9c] text-white ring-[#002d9c]',
  Transversal: 'bg-field text-ink-2 ring-line',
}
export const SELO_CLS = {
  falso_positivo: 'bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]',
}
export const RELACAO = {
  direta: 'Oportunidade direta', indireta: 'Oportunidade indireta (via parceiro)', a_validar: 'Relação a validar', sem: 'Sem relação',
}

export function Badge({ children, className = '', title }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-[11px] font-medium leading-4 ring-1 ring-inset ${className || 'bg-field text-ink-2 ring-line'}`}>
      {children}
    </span>
  )
}

export function PortfolioBadge({ c }) {
  const label = portfolioLabel(c?.portfolio)
  if (!label) return null
  return <Badge className={PORTFOLIO_CLS[label]}>{label}</Badge>
}

/** Selo de SOC. Com oferta TLS: azul cheio "SOC". Só-SOC: azul tracejado, deixa claro que está fora do portfólio. */
export function SocBadge({ r }) {
  const kind = socBadgeKind(r)
  if (!kind) return null
  if (kind === 'soc') {
    return <Badge className="bg-brand text-white ring-brand" title="Security Operations Center: o texto fala de centro de operações de segurança ou serviço afim">SOC</Badge>
  }
  return (
    <span data-soc="so_soc" title="Fala de SOC, mas nenhuma oferta TLS casou: sem nota, fora do CRM automático e das contagens do portfólio"
      className="inline-flex items-center gap-1 rounded-sm border border-dashed border-brand bg-white px-1.5 py-0.5 text-[11px] font-medium leading-4 text-brand-dark">
      SOC · fora do portfólio TLS
    </span>
  )
}

/** Atalhos de filtro (chips com contador): SOC, órgãos prioritários, favoritos. Ligado = azul cheio. */
export function Atalhos({ itens }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-[13px]" role="group" aria-label="Atalhos de filtro">
      <span className="text-muted">Atalhos:</span>
      {itens.map((a) => (
        <button key={a.key} type="button" aria-pressed={a.on} title={a.title} onClick={() => a.onChange(!a.on)}
          className={`inline-flex h-8 items-center gap-1.5 px-3 ring-1 ring-inset ${a.on ? 'bg-brand text-white ring-brand' : 'bg-white text-ink-2 ring-line hover:bg-brand-soft'}`}>
          {a.label} <small className={`num text-[12px] ${a.on ? 'text-[#d0e2ff]' : 'text-muted'}`}>{(a.n ?? 0).toLocaleString('pt-BR')}</small>
        </button>
      ))}
    </div>
  )
}

/** Nota de aderência 0–100 e faixas — iguais à versão anterior do Radar (b524406). */
export const FAIXA = {
  alta: { label: 'Alta prioridade', cls: 'bg-[#defbe6] text-[#0e6027] ring-[#a7f0ba]', bar: '#198038' },
  analisar: { label: 'Analisar', cls: 'bg-brand-soft text-brand-dark ring-[#a6c8ff]', bar: '#0f62fe' },
  indireto: { label: 'Potencial indireto', cls: 'bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]', bar: '#b28600' },
  baixa: { label: 'Baixa aderência', cls: 'bg-field text-muted ring-line', bar: '#8d8d8d' },
}
export const SCORE_MIN_OPTS = [
  { value: '80', label: '80+ alta prioridade' }, { value: '60', label: '60+ analisar' }, { value: '40', label: '40+ potencial indireto' }]

export function ScoreBadge({ c }) {
  if (!c || c.score == null) return null
  const f = FAIXA[c.faixa] || FAIXA.baixa
  return (
    <div className="flex items-center gap-2" title={`Aderência TLS ${c.score}/100 — ${f.label}`}>
      <div className="num text-2xl font-semibold leading-none" style={{ color: f.bar }}>{c.score}</div>
      <div className="flex flex-col gap-1">
        <div className="h-1.5 w-16 bg-line"><div className="h-1.5" style={{ width: `${c.score}%`, background: f.bar }} /></div>
        <span className="text-[11px] font-medium text-ink-2">{f.label}</span>
      </div>
    </div>
  )
}

/** Família principal (e a segunda, se casou duas ou mais). */
export function FamiliaChips({ c, familias }) {
  const ids = (c?.familias || []).slice(0, 2)
  if (!ids.length) return null
  return ids.map((id, i) => (
    <Badge key={id} className={i === 0 ? 'bg-brand-soft text-brand-dark ring-[#a6c8ff]' : 'bg-white text-brand-dark ring-[#a6c8ff]'}
      title={i === 0 ? 'Família principal' : 'Também casou esta família'}>{familias?.[id]?.nome || id}</Badge>
  ))
}

export function Selos({ c, detalhe = false }) {
  // só selos conhecidos (o de "oferta indisponível no Brasil" saiu; dados antigos ainda podem trazê-lo)
  const selos = (c?.selos || []).filter((s) => SELO_CLS[s.tipo])
  if (!selos.length) return null
  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap gap-1">
        {selos.map((s) => <Badge key={s.tipo} className={SELO_CLS[s.tipo]} title={s.detalhe}>{s.texto}</Badge>)}
      </div>
      {detalhe ? selos.map((s) => <p key={s.tipo} className="text-[12px] text-ink-2">{s.detalhe}</p>) : null}
    </div>
  )
}

/** Texto com os termos que deram match destacados. */
export function Highlight({ text, terms }) {
  return highlightParts(text, terms).map((p, i) => (p.hit
    ? <mark key={i} className="bg-[#fcf4d6] px-0.5 text-inherit">{p.text}</mark>
    : <span key={i}>{p.text}</span>))
}

export function Casou({ r }) {
  if (!r._casou?.length) return null
  return <p className="mt-1 text-[12px] text-brand-dark"><span className="text-muted">casou: </span>{r._casou.join(', ')}</p>
}

/** Controle segmentado Tudo / Logo / MVS, com contadores que respeitam os demais filtros. */
export function PortfolioSwitch({ value, onChange, counts }) {
  const opts = [['tudo', 'Tudo'], ['logo', 'Logo'], ['mvs', 'MVS']]
  return (
    <div role="radiogroup" aria-label="Portfólio" className="inline-flex bg-white ring-1 ring-line">
      {opts.map(([k, label]) => {
        const on = (value || 'tudo') === k
        return (
          <button key={k} type="button" role="radio" aria-checked={on} onClick={() => onChange(k)}
            className={`px-4 py-1.5 text-[13px] ${on ? 'bg-ink text-white' : 'text-ink-2 hover:bg-field'}`}>
            {label} <span className={`num ${on ? 'text-[#c6c6c6]' : 'text-muted'}`}>({(counts?.[k] ?? 0).toLocaleString('pt-BR')})</span>
          </button>
        )
      })}
    </div>
  )
}

export const SEARCH_HINT = 'Separe termos por vírgula para buscar qualquer um deles. Use aspas para frase exata.'
export const SEARCH_PLACEHOLDER = 'ex.: switch cisco · vírgula = qualquer termo · "aspas" = frase exata'

export function isSafeUrl(u) {
  return typeof u === 'string' && /^https?:\/\/[^\s"<>]+\.[^\s"<>]+$/i.test(u)
}

export function ExtLink({ href, children, className = '', title }) {
  if (!isSafeUrl(href)) return null
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" title={title || href} className={className}>
      {children}
    </a>
  )
}

const ArrowIcon = () => (
  <svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true" className="shrink-0"><path fill="currentColor" d="M13 14H3a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1h4v1H3v10h10V9h1v4a1 1 0 0 1-1 1zM10 1v1h3.3L8.6 6.7l.7.7L14 2.7V6h1V1z" /></svg>
)

/** Botões de acesso direto: portal de origem (link oficial informado ao PNCP) + PNCP. */
// Só a página inicial do portal (sem caminho) não leva ao processo: não conta como link direto.
const linkDireto = (u) => (isSafeUrl(u) && /^https?:\/\/[^/]+\/.+/i.test(u) ? u : null)

export function PortalLinks({ links, compact = false }) {
  const origem = linkDireto(links?.origem)
  const processo = linkDireto(links?.processo_eletronico)
  const btn = 'inline-flex items-center gap-1.5 px-3 py-1.5 text-[13px] font-medium whitespace-nowrap'
  return (
    <div className="flex flex-wrap items-center gap-2">
      {origem ? (
        <ExtLink href={origem} className={`${btn} bg-brand text-white hover:bg-brand-dark`} title={`Abrir no portal de origem: ${origem}`}>
          Abrir no Portal de Compras <ArrowIcon />
        </ExtLink>
      ) : null}
      <ExtLink href={links?.pncp} className={`${btn} ${origem ? 'bg-white text-brand ring-1 ring-inset ring-brand hover:bg-brand-soft' : 'bg-brand text-white hover:bg-brand-dark'}`}>
        {origem ? 'PNCP' : 'Abrir no PNCP'} <ArrowIcon />
      </ExtLink>
      {!compact && (
        <ExtLink href={processo} className={`${btn} text-brand hover:underline`}>Processo eletrônico <ArrowIcon /></ExtLink>
      )}
      {origem && links?.origem_portal ? (
        <span className="text-[11px] text-muted">Portal: {links.origem_portal}</span>
      ) : null}
      {!origem ? (
        <span className="text-[11px] text-muted">Endereço direto do portal de origem não identificado — use o PNCP.</span>
      ) : null}
    </div>
  )
}

export function Kpi({ label, value, hint, accent, onClick }) {
  const Tag = onClick ? 'button' : 'div'
  return (
    <Tag onClick={onClick} className={`flex flex-col gap-1 bg-white p-4 text-left ${onClick ? 'cursor-pointer hover:bg-[#e8e8e8]' : ''}`}>
      <span className="text-[12px] text-ink-2">{label}</span>
      <span className="num text-[28px] font-normal leading-tight" style={accent ? { color: accent } : undefined}>{value}</span>
      {hint ? <span className="text-[11px] text-muted">{hint}</span> : null}
    </Tag>
  )
}

export function Field({ label, children, className = '', as = 'label' }) {
  const Tag = as  // 'div' quando o conteúdo tem mais de um controle (rótulo não pode conter rótulo)
  return (
    <Tag className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <span className="text-[11px] text-ink-2">{label}</span>
      {children}
    </Tag>
  )
}

export const inputCls = 'h-9 w-full min-w-0 border-0 border-b border-[#8d8d8d] bg-field px-2 text-[13px] outline-none focus:border-brand focus:ring-2 focus:ring-brand focus:ring-inset'

export function Select({ value, onChange, options, placeholder = 'Todos' }) {
  return (
    <select value={value ?? ''} onChange={(e) => onChange(e.target.value)} className={inputCls}>
      <option value="">{placeholder}</option>
      {options.map((o) => (typeof o === 'string'
        ? <option key={o} value={o}>{o}</option>
        : <option key={o.value} value={o.value}>{o.label}</option>))}
    </select>
  )
}

export function Star({ on, onClick, title }) {
  return (
    <button type="button" onClick={onClick} title={title || (on ? 'Remover dos favoritos' : 'Favoritar')}
      aria-pressed={on} className={`p-1 text-[18px] leading-none ${on ? 'text-[#f1c21b]' : 'text-[#c6c6c6] hover:text-ink-2'}`}>
      {on ? '★' : '☆'}
    </button>
  )
}

export function KV({ k, v, mono }) {
  return (
    <div className="flex flex-col gap-0.5 py-1.5">
      <dt className="text-[11px] text-muted">{k}</dt>
      <dd className={`text-[13px] break-words ${mono ? 'font-mono' : ''}`}>{v ?? <span className="text-muted">Não informado</span>}</dd>
    </div>
  )
}

export const valueOrNA = (v) => money(v) || 'Não informado'
export const dateOrNA = (s, t) => fmtDate(s, t) || 'Não informado'

export function Empty({ children }) {
  return <div className="bg-white p-8 text-center text-[13px] text-muted">{children}</div>
}


const VALOR_ATALHOS = [['', 'Sem mínimo'], ['10000', 'R$ 10 mil'], ['50000', 'R$ 50 mil'], ['100000', 'R$ 100 mil'],
  ['500000', 'R$ 500 mil'], ['1000000', 'R$ 1 mi']]

/** Valor mínimo com atalhos (ou valor digitado) + "Ocultar sem valor". */
export function ValorMinimo({ value, onChange, ocultar, onOcultar }) {
  const atalho = VALOR_ATALHOS.some(([v]) => v === String(value ?? ''))
  const [outro, setOutro] = useState(!atalho)
  return (
    <div className="flex flex-col gap-1">
      <div className="flex gap-1">
        <select aria-label="Valor mínimo (atalhos)" className={inputCls} value={outro ? 'outro' : String(value ?? '')}
          onChange={(e) => {
            if (e.target.value === 'outro') { setOutro(true); return }
            setOutro(false); onChange(e.target.value)
          }}>
          {VALOR_ATALHOS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          <option value="outro">Outro valor…</option>
        </select>
        {outro ? (
          <input aria-label="Valor mínimo (R$)" type="number" min="0" step="1000" className={`${inputCls} w-32`} value={value ?? ''}
            placeholder="R$" onChange={(e) => onChange(e.target.value)} />
        ) : null}
      </div>
      <label className="flex items-center gap-1.5 text-[11px] text-ink-2">
        <input type="checkbox" aria-label="Ocultar sem valor" checked={Boolean(ocultar)} onChange={(e) => onOcultar(e.target.checked)} /> Ocultar sem valor
      </label>
    </div>
  )
}

/** Selos comerciais do card: atestado (atende/próximo) e vendedor do território. */
export function ComercialBadges({ c }) {
  const n = c?.atestados?.nivel
  const t = c?.territorio
  return (
    <>
      {n === 'atende' ? <Badge className="bg-[#defbe6] text-[#0e6027] ring-[#a7f0ba]" title={(c.atestados.lista || []).filter((a) => a.nivel === 'atende').map((a) => a.titulo).join(' · ')}>Atestado: atende</Badge> : null}
      {n === 'proximo' ? <Badge className="bg-[#fcf4d6] text-[#8e6a00] ring-[#f1c21b]" title={(c.atestados.lista || []).map((a) => a.titulo).join(' · ')}>Atestado: próximo</Badge> : null}
      {t?.bsb ? (
        <Badge className={t.via === 'uf' ? 'bg-white text-[#00539a] ring-[#82cfff]' : 'bg-[#e5f6ff] text-[#00539a] ring-[#82cfff]'}
          title={t.via === 'uf' ? `Sem conta na carteira: atribuída a ${t.bsb}, que tem a maior parte das contas em ${t.uf}` : `Território: ${t.bsb}${t.renovacao ? ` · renovação: ${t.renovacao}` : ''}`}>
          {t.bsb}{t.via === 'uf' ? ` · UF ${t.uf}` : ''}
        </Badge>
      ) : null}
      {c && 'territorio' in c && !t?.bsb ? <SemDono t={t} /> : null}
    </>
  )
}

/** Selo em destaque: órgão sem vendedor BSB na carteira (ninguém está olhando esta conta). */
export function SemDono({ t, grande = false }) {
  const motivo = t ? `conta na carteira sem vendedor BSB${t.renovacao ? ` (renovação: ${t.renovacao})` : ''}` : 'órgão fora da carteira de territórios'
  return (
    <span title={`SEM DONO: ${motivo}. O gestor pode pedir para um vendedor olhar.`}
      className={`inline-flex items-center whitespace-nowrap bg-[#da1e28] font-semibold uppercase tracking-wide text-white ${grande ? 'px-2 py-1 text-[12px]' : 'px-1.5 py-0.5 text-[11px]'}`}>
      (SEM DONO)
    </span>
  )
}

/** Exporta para Excel exatamente o que os filtros mostram (todas as páginas, não só as visíveis). */
export function BotaoExcel({ n, onClick }) {
  const [estado, setEstado] = useState('')
  return (
    <button type="button" disabled={!n || estado === 'gerando'} title="Baixa uma planilha .xlsx com todas as oportunidades do filtro atual"
      className="h-8 px-3 text-[13px] text-[#0e6027] ring-1 ring-[#a7f0ba] hover:bg-[#defbe6] disabled:opacity-50"
      onClick={async () => { setEstado('gerando'); try { await onClick() } finally { setEstado('') } }}>
      {estado === 'gerando' ? 'Gerando planilha…' : `Exportar Excel (${(n || 0).toLocaleString('pt-BR')})`}
    </button>
  )
}
