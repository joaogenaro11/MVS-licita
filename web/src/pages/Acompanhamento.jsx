import { useMemo, useState } from 'react'
import { EtapaBadge } from '../components/CRMSection.jsx'
import { useMotivoLixo } from '../components/MotivoLixo.jsx'
import { Badge, Empty, FAIXA, inputCls, Kpi, TIPO } from '../components/ui.jsx'
import { ABERTAS, agenda, crmCSV, ETAPAS, hojeISO, QUALIFICADAS, resumoMotivos, resumoPorDono, valorDe } from '../lib/crm.js'
import { fmtDate, moneyCompact } from '../lib/format.js'
import { configToText, parseConfigText } from '../lib/private.js'

const somar = (n) => hojeISO(new Date(Date.now() + n * 86400000))

/** CRM: agenda do dia, pedidos do gestor, funil por etapa; gestor vê a equipe e filtra por vendedor. */
export default function Acompanhamento({ data, ctx, onOpen }) {
  const crm = ctx.crm
  const porId = useMemo(() => new Map([...data.items, ...data.atas].map((r) => [r.id, r])), [data])
  const [vendedor, setVendedor] = useState(crm.isGestor ? '' : crm.me)   // '' = toda a equipe (gestor)
  const [busca, setBusca] = useState('')
  const [encerradas, setEncerradas] = useState(false)
  const [verLixo, setVerLixo] = useState(false)
  const hoje = hojeISO()

  const visiveis = useMemo(() => {
    const base = crm.isGestor ? (vendedor ? crm.rows.filter((c) => c.dono === vendedor) : crm.rows) : crm.meus
    const q = busca.trim().toLowerCase()
    if (!q) return base
    return base.filter((c) => [c.codigo_oportunidade, c.snapshot?.objeto, c.snapshot?.orgao, c.parceiro, c.observacao, c.item_id]
      .some((v) => (v || '').toLowerCase().includes(q)))
  }, [crm.rows, crm.meus, crm.isGestor, vendedor, busca])
  const ag = useMemo(() => agenda(visiveis, crm.me, hoje), [visiveis, crm.me, hoje])
  const resumo = useMemo(() => resumoPorDono(crm.rows, hoje), [crm.rows, hoje])
  const abertas = visiveis.filter((c) => ABERTAS.includes(c.etapa))
  const noLixo = visiveis.filter((c) => c.etapa === 'lixo')
  const encerradasN = visiveis.length - abertas.length - noLixo.length
  const qualificadas = visiveis.filter((c) => QUALIFICADAS.includes(c.etapa))
  const valorQualificado = qualificadas.reduce((s, c) => s + valorDe(c), 0)
  const novos = visiveis.filter((c) => c.etapa === 'novo')
  const automaticos = novos.filter((c) => c.origem === 'alta_aderencia').length
  const mostraDono = crm.isGestor && !vendedor && crm.equipe.length > 1

  const abrir = (c) => { const r = porId.get(c.item_id); if (r) onOpen(r) }
  const adiar = (c, n) => crm.salvar({ id: c.item_id, tipo: c.tipo }, { proximo_acompanhamento: somar(n) }, c.dono).catch(() => {})
  const [dialogoLixo, pedirMotivo] = useMotivoLixo()
  const mover = async (c, etapa) => {
    const motivo = etapa === 'lixo' ? await pedirMotivo(1) : null
    if (etapa === 'lixo' && !motivo) return
    crm.salvar({ id: c.item_id, tipo: c.tipo }, { etapa, motivo_lixo: motivo }, c.dono).catch(() => {})
  }
  const exportar = () => {
    const blob = new Blob([crmCSV(visiveis, crm.nomeDe)], { type: 'text/csv;charset=utf-8' })
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `crm-radar-tls-${hoje}.csv` })
    a.click(); URL.revokeObjectURL(a.href)
  }
  // seleção múltipla: mudar a etapa ou jogar no lixo várias de uma vez
  const [sel, setSel] = useState(() => new Set())
  const [msgSel, setMsgSel] = useState('')
  const idsVisiveis = useMemo(() => new Set(visiveis.map((c) => c.id)), [visiveis])
  const selecionadas = [...sel].filter((id) => idsVisiveis.has(id))
  const alternar = (id) => setSel((old) => { const n = new Set(old); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const marcarTodas = (lista, on) => setSel((old) => { const n = new Set(old); lista.forEach((c) => (on ? n.add(c.id) : n.delete(c.id))); return n })
  const emLote = async (etapa) => {
    const n = selecionadas.length
    if (!n) return
    const motivo = etapa === 'lixo' ? await pedirMotivo(n) : null
    if (etapa === 'lixo' && !motivo) return
    try {
      await crm.salvarVarios(selecionadas, { etapa, motivo_lixo: motivo })
      setMsgSel(`${n} oportunidade(s) ${etapa === 'lixo' ? 'foram para o lixo' : `movidas para ${ETAPAS.find((e) => e.id === etapa)?.label}`}.`)
      setSel(new Set())
    } catch (e) { setMsgSel(`Erro: ${e.message}`) }
  }
  const card = (c, extra) => <CrmCard key={c.id} c={c} r={porId.get(c.item_id)} crm={crm} hoje={hoje} mostraDono={mostraDono} onOpen={abrir} onAdiar={adiar} onMover={mover} extra={extra}
    selecionado={sel.has(c.id)} onSelecionar={() => alternar(c.id)} />
  const marcaColuna = (lista, rotulo) => {
    const todas = lista.length > 0 && lista.every((c) => sel.has(c.id))
    return <input type="checkbox" aria-label={`Selecionar todas: ${rotulo}`} title="Selecionar todas desta coluna" checked={todas}
      disabled={!lista.length} onChange={(e) => marcarTodas(lista, e.target.checked)} />
  }

  return (
    <div className="flex flex-col gap-6">
      {dialogoLixo}
      {!crm.shared ? (
        <p className="border-l-4 border-warn bg-white px-3 py-2 text-[12px]">
          CRM salvo <strong>somente neste navegador</strong> (Supabase não configurado — ver README).
        </p>
      ) : null}
      {crm.error || ctx.favoritos.error ? <p className="text-[12px] text-bad">Erro no banco: {crm.error || ctx.favoritos.error}</p> : null}

      <div className="flex flex-wrap items-end gap-3">
        {crm.isGestor && crm.equipe.length > 1 ? (
          <label className="flex w-64 flex-col gap-1 text-[11px] text-ink-2">Vendedor
            <select className={inputCls} value={vendedor} onChange={(e) => setVendedor(e.target.value)} aria-label="Vendedor">
              <option value="">Toda a equipe</option>
              {crm.equipe.map((u) => <option key={u.user_id} value={u.user_id}>{crm.nomeDe(u.user_id)}</option>)}
            </select></label>
        ) : null}
        <label className="flex w-72 flex-col gap-1 text-[11px] text-ink-2">Buscar no CRM
          <input className={inputCls} placeholder="código/SC, órgão, objeto, parceiro…" value={busca} onChange={(e) => setBusca(e.target.value)} /></label>
        <button className="ml-auto h-9 px-3 text-[13px] text-brand ring-1 ring-line hover:bg-brand-soft" onClick={exportar} disabled={!visiveis.length}>Exportar CSV</button>
      </div>

      <div className="grid grid-cols-2 gap-px bg-line sm:grid-cols-5">
        <Kpi label="Acompanhamentos de hoje" value={ag.hoje.length} accent={ag.atrasados ? '#da1e28' : '#0f62fe'} hint={ag.atrasados ? `${ag.atrasados} atrasado(s)` : 'em dia'} />
        <Kpi label="Pedidos do gestor" value={ag.pedidos.length} accent="#6929c4" hint="ainda não vistos" />
        <Kpi label="Novos" value={novos.length} hint={automaticos ? `${automaticos} automáticos (aderência 80+)` : `${abertas.length} em aberto no total`} />
        <Kpi label="Proposta / negociação" value={visiveis.filter((c) => ['proposta', 'negociacao'].includes(c.etapa)).length} accent="#8a3ffc" />
        <Kpi label="Valor qualificado" value={moneyCompact(valorQualificado) || 'R$ 0'} accent="#198038"
          hint={`${qualificadas.length} em qualificando, proposta ou negociação`} />
      </div>

      {mostraDono && crm.equipe.length > 1 ? (
        <section className="flex flex-col gap-2">
          <h2 className="text-[16px] font-semibold">Equipe</h2>
          <div className="overflow-x-auto bg-white">
            <table className="w-full text-left text-[13px]">
              <thead className="text-[11px] text-muted"><tr>
                <th className="px-3 py-2">Vendedor</th><th className="px-3 text-right">Novos</th><th className="px-3 text-right">Em aberto</th><th className="px-3 text-right">Hoje</th>
                <th className="px-3 text-right">Atrasados</th><th className="px-3 text-right">Pedidos não vistos</th><th className="px-3 text-right">Proposta/negoc.</th>
                <th className="px-3 text-right">Ganhos</th><th className="px-3 text-right">Valor qualificado</th><th className="px-3 text-right">Lixo</th></tr></thead>
              <tbody>
                {crm.equipe.map((u) => {
                  const s = resumo[u.user_id] || {}
                  return (
                    <tr key={u.user_id} className="border-t border-line">
                      <td className="px-3 py-2"><button className="text-brand hover:underline" onClick={() => setVendedor(u.user_id)}>{crm.nomeDe(u.user_id)}</button>
                        {u.papel !== 'usuario' ? <span className="ml-1 text-[11px] text-muted">({u.papel})</span> : null}</td>
                      <td className="num px-3 text-right">{s.novos || 0}</td>
                      <td className="num px-3 text-right">{s.abertas || 0}</td>
                      <td className="num px-3 text-right">{s.hoje || 0}</td>
                      <td className={`num px-3 text-right ${s.atrasados ? 'text-bad' : ''}`}>{s.atrasados || 0}</td>
                      <td className="num px-3 text-right">{s.pedidos || 0}</td>
                      <td className="num px-3 text-right">{s.proposta || 0}</td>
                      <td className="num px-3 text-right">{s.ganhos || 0}</td>
                      <td className="num px-3 text-right">{moneyCompact(s.valorQualificado) || '—'}</td>
                      <td className="num px-3 text-right text-muted">{s.lixo || 0}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="flex flex-col gap-2 lg:col-span-2">
          <h2 className="text-[16px] font-semibold">Acompanhamentos de hoje{ag.atrasados ? <span className="ml-2 text-[13px] font-normal text-bad">({ag.atrasados} atrasado{ag.atrasados > 1 ? 's' : ''})</span> : null}</h2>
          {ag.hoje.length ? <ul className="flex flex-col gap-px bg-line max-h-[26rem] overflow-y-auto overscroll-contain" aria-label="Acompanhamentos de hoje">{ag.hoje.map((c) => card(c))}</ul>
            : <Empty>Nada para hoje. {ag.semana.length ? `${ag.semana.length} acompanhamento(s) nos próximos 7 dias.` : ''}</Empty>}
          <p className="text-[11px] text-muted">Só entra aqui o que tem data de acompanhamento marcada por alguém. As oportunidades automáticas (80+) ficam no funil, em Novo, até você marcar uma data.</p>
          {ag.semana.length ? (
            <details className="bg-white">
              <summary className="cursor-pointer px-3 py-2 text-[13px] text-brand">Próximos 7 dias ({ag.semana.length})</summary>
              <ul className="flex flex-col gap-px bg-line max-h-[26rem] overflow-y-auto overscroll-contain">{ag.semana.map((c) => card(c))}</ul>
            </details>
          ) : null}
        </section>
        <aside className="flex flex-col gap-2">
          <h2 className="text-[16px] font-semibold">Pedidos do gestor</h2>
          {ag.pedidos.length ? (
            <ul className="flex flex-col gap-px bg-line max-h-[26rem] overflow-y-auto overscroll-contain" aria-label="Pedidos do gestor">
              {ag.pedidos.map((c) => card(c, (
                <button className="text-[12px] text-brand hover:underline" onClick={() => crm.marcarVisto(c)}>Ok, vi</button>
              )))}
            </ul>
          ) : <Empty>Nenhum pedido pendente.</Empty>}
        </aside>
      </div>

      <section className="flex flex-col gap-2">
        {selecionadas.length ? (
          <div role="toolbar" aria-label="Ações nas selecionadas"
            className="sticky top-12 z-20 flex flex-wrap items-center gap-3 border-l-4 border-brand bg-white px-4 py-2 text-[13px] shadow">
            <strong>{selecionadas.length} selecionada{selecionadas.length > 1 ? 's' : ''}</strong>
            <label className="flex items-center gap-2 text-ink-2">Mover para
              <select className="h-8 bg-white px-2 ring-1 ring-line" value="" aria-label="Mover selecionadas para a etapa"
                onChange={(e) => e.target.value && emLote(e.target.value)}>
                <option value="">escolha a etapa…</option>
                {ETAPAS.filter((e) => e.id !== 'lixo').map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}
              </select>
            </label>
            {selecionadas.some((id) => visiveis.find((c) => c.id === id)?.etapa !== 'lixo')
              ? <button className="bg-[#da1e28] px-3 py-1 text-white hover:bg-[#a2191f]" onClick={() => emLote('lixo')}>Jogar no lixo</button> : null}
            {selecionadas.some((id) => visiveis.find((c) => c.id === id)?.etapa === 'lixo')
              ? <button className="px-3 py-1 text-brand ring-1 ring-line hover:bg-brand-soft" onClick={() => emLote('novo')}>Tirar do lixo</button> : null}
            <button className="ml-auto text-brand hover:underline" onClick={() => setSel(new Set())}>limpar seleção</button>
          </div>
        ) : null}
        {msgSel ? <p role="status" className="text-[12px] text-ink-2">{msgSel}</p> : null}
        <div className="flex items-baseline justify-between">
          <h2 className="text-[16px] font-semibold">Funil</h2>
          <span className="flex gap-4">
            <button className="text-[13px] text-brand hover:underline" onClick={() => setEncerradas(!encerradas)}>
              {encerradas ? 'ocultar encerradas' : `ver encerradas (${encerradasN})`}</button>
            <button className="text-[13px] text-brand hover:underline" onClick={() => setVerLixo(!verLixo)} aria-pressed={verLixo}>
              {verLixo ? 'fechar lixo' : `lixo (${noLixo.length})`}</button>
          </span>
        </div>
        {!visiveis.length ? <Empty>{crm.loaded ? 'Nenhuma oportunidade no CRM. Abra uma oportunidade e use “Salvar no meu CRM”.' : 'Carregando…'}</Empty> : (
          <div className="grid grid-cols-1 items-start gap-3 md:grid-cols-2 xl:grid-cols-4">
            {ETAPAS.filter((e) => e.id !== 'lixo' && (encerradas || ABERTAS.includes(e.id))).map((e) => {
              const lista = visiveis.filter((c) => c.etapa === e.id)
                .sort((a, b) => (a.proximo_acompanhamento || '9999').localeCompare(b.proximo_acompanhamento || '9999'))
              return (
                <div key={e.id} className="flex min-w-0 flex-col gap-px bg-line" data-etapa={e.id}>
                  <div className="flex items-center justify-between bg-white px-3 py-2" style={{ borderTop: `3px solid ${e.cor}` }}>
                    <label className="flex items-center gap-2"><span className="flex">{marcaColuna(lista, e.label)}</span><strong className="text-[13px]">{e.label}</strong></label>
                    <span className="num text-[12px] text-muted">{lista.length}</span>
                  </div>
                  {lista.length ? (
                    <ul className="flex max-h-[34rem] flex-col gap-px overflow-y-auto overscroll-contain bg-line" aria-label={`Funil: ${e.label}`}>
                      {lista.map((c) => card(c))}
                    </ul>
                  ) : <div className="bg-white px-3 py-3 text-[12px] text-muted">—</div>}
                </div>
              )
            })}
          </div>
        )}
        {verLixo ? (
          <div className="flex flex-col gap-px bg-line" data-etapa="lixo">
            <div className="flex items-center gap-2 bg-white px-3 py-2 text-[12px] text-ink-2">
              {marcaColuna(noLixo, 'Lixo')}
              <span><strong>Lixo</strong> — fora do funil e da agenda; a coleta automática não coloca de novo. “Tirar do lixo” volta para Novo.</span>
            </div>
            {noLixo.length ? (
              <div className="bg-white px-3 py-2 text-[12px] text-ink-2" aria-label="Motivos do lixo">
                <strong className="mr-2">Motivos:</strong>
                {resumoMotivos(noLixo).map(([m, n]) => <span key={m} className="mr-3 inline-block">{m} <span className="num text-muted">({n})</span></span>)}
              </div>
            ) : null}
            {noLixo.length ? <ul className="flex flex-col gap-px bg-line max-h-[26rem] overflow-y-auto overscroll-contain">{noLixo.map((c) => card(c))}</ul> : null}
            {!noLixo.length ? <div className="bg-white px-3 py-3 text-[12px] text-muted">Lixo vazio.</div> : null}
          </div>
        ) : null}
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <Favoritos data={data} ctx={ctx} onOpen={onOpen} />
        <ConfigEditor ctx={ctx} />
      </div>
    </div>
  )
}

function CrmCard({ c, r, crm, hoje, mostraDono, onOpen, onAdiar, onMover, extra, selecionado, onSelecionar }) {
  const s = c.snapshot || {}
  const atrasado = c.proximo_acompanhamento && c.proximo_acompanhamento < hoje && ABERTAS.includes(c.etapa)
  const pedido = c.atribuido_por && c.atribuido_por !== c.dono
  return (
    <li className={`flex flex-col gap-1 p-3 ${selecionado ? 'bg-brand-soft' : 'bg-white'}`} data-crm-id={c.id}>
      <div className="flex flex-wrap items-center gap-1.5">
        {onSelecionar ? <input type="checkbox" checked={Boolean(selecionado)} onChange={onSelecionar} aria-label="Selecionar oportunidade" /> : null}
        <EtapaBadge etapa={c.etapa} />
        {c.codigo_oportunidade ? <span className="font-mono text-[11px] text-ink-2">{c.codigo_oportunidade}</span> : null}
        {mostraDono ? <span className="text-[11px] text-ink-2">· {crm.nomeDe(c.dono)}</span> : null}
        {pedido && !c.visto_em ? <Badge className="bg-[#f6f2ff] text-[#6929c4] ring-[#d4bbff]">pedido de {crm.nomeDe(c.atribuido_por)}</Badge> : null}
        {c.origem === 'alta_aderencia' ? <Badge className="bg-[#defbe6] text-[#0e6027] ring-[#a7f0ba]" title="Entrou sozinha: aderência 80+ no seu território">automático 80+</Badge> : null}
      </div>
      {r ? (
        <button className="text-left text-[13px] hover:text-brand" onClick={() => onOpen(c)}><span className="clamp-2">{r.objeto || s.objeto}</span></button>
      ) : (
        <span className="text-[13px]"><span className="clamp-2">{s.objeto || c.item_id}</span>
          <span className="text-[11px] text-muted"> (fora da base publicada{s.pncp ? <> · <a className="text-brand" href={s.pncp} target="_blank" rel="noopener noreferrer">PNCP ↗</a></> : null})</span></span>
      )}
      <div className="text-[11px] text-muted">{r?.orgao?.nome || s.orgao}{s.uf ? ` · ${s.uf}` : ''}
        {c.valor_negocio != null || s.valor ? ` · ${moneyCompact(c.valor_negocio ?? s.valor)}` : ''}</div>
      {pedido && c.mensagem_atribuicao ? <p className="text-[12px] text-[#6929c4]">“{c.mensagem_atribuicao}”</p> : null}
      {c.etapa === 'lixo' && c.motivo_lixo ? <p className="text-[11px] text-muted">Motivo: {c.motivo_lixo}</p> : null}
      <div className="flex flex-wrap items-center gap-3 text-[11px]">
        {c.proximo_acompanhamento ? (
          <span className={atrasado ? 'font-semibold text-bad' : 'text-ink-2'}>
            {c.proximo_acompanhamento === hoje ? 'Hoje' : atrasado ? `Atrasado (${fmtDate(c.proximo_acompanhamento)})` : fmtDate(c.proximo_acompanhamento)}</span>
        ) : <span className="text-muted">sem data</span>}
        {ABERTAS.includes(c.etapa) ? (
          <>
            <button className="text-brand hover:underline" onClick={() => onAdiar(c, 1)} title="Próximo acompanhamento amanhã">amanhã</button>
            <button className="text-brand hover:underline" onClick={() => onAdiar(c, 7)} title="Próximo acompanhamento em 1 semana">+1 semana</button>
          </>
        ) : null}
        {c.etapa === 'lixo'
          ? <button className="text-brand hover:underline" onClick={() => onMover(c, 'novo')}>tirar do lixo</button>
          : <button className="ml-auto text-muted hover:text-bad hover:underline" onClick={() => onMover(c, 'lixo')} title="Não é da equipe: sai do funil e da agenda">lixo</button>}
        {extra}
      </div>
    </li>
  )
}

function Favoritos({ data, ctx, onOpen }) {
  const favs = useMemo(() => [...data.items, ...data.atas].filter((r) => ctx.isFav(r.id)), [data, ctx])
  return (
    <section className="flex flex-col gap-2 lg:col-span-2">
      <h2 className="text-[16px] font-semibold">Meus favoritos <span className="text-[12px] font-normal text-muted">(pessoais)</span></h2>
      {!favs.length ? <Empty>Nenhum favorito. Use a estrela nas oportunidades.</Empty> : (
        <ul className="flex max-h-[26rem] flex-col gap-px overflow-y-auto overscroll-contain bg-line">
          {favs.map((r) => (
            <li key={r.id} className="flex items-start gap-3 bg-white p-3">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap gap-1.5">
                  <Badge className="bg-ink text-white ring-ink">{TIPO[r.tipo]}</Badge>
                  {ctx.crm.doItem(r.id).filter((c) => c.dono === ctx.crm.me).map((c) => <EtapaBadge key={c.id} etapa={c.etapa} />)}
                </div>
                <button className="mt-1 block text-left text-[13px] hover:text-brand" onClick={() => onOpen(r)}><span className="clamp-2">{r.objeto}</span></button>
                <div className="text-[11px] text-muted">{r.orgao?.nome}</div>
              </div>
              {r.classificacao?.score != null ? (
                <span className="num text-[18px] font-semibold" style={{ color: (FAIXA[r.classificacao.faixa] || FAIXA.baixa).bar }}>{r.classificacao.score}</span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function ConfigEditor({ ctx }) {
  const { config, save, shared } = ctx.commercial
  const [text, setText] = useState(() => configToText(config))
  const [msg, setMsg] = useState('')
  const [open, setOpen] = useState(false)
  return (
    <section className="self-start bg-white p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-[14px] font-semibold">Configuração comercial privada</h2>
        <button className="text-[12px] text-brand hover:underline" onClick={() => { setText(configToText(config)); setOpen(!open) }}>{open ? 'fechar' : 'editar'}</button>
      </div>
      <p className="mt-1 text-[11px] text-muted">
        Órgãos prioritários ({config.priority_orgs.length}), parceiros de referência ({config.partners.length}) e notas por fabricante
        ({Object.keys(config.vendor_notes || {}).length}). {shared ? 'Compartilhada com a equipe (banco protegido por login).' : 'Salva somente neste navegador.'} Nunca é publicada no site.
      </p>
      {open ? (
        <div className="mt-2 flex flex-col gap-2">
          <textarea rows={14} className={`${inputCls} h-auto py-2 font-mono text-[12px]`} value={text} onChange={(e) => setText(e.target.value)} />
          <button className="bg-ink py-1.5 text-[13px] text-white" onClick={async () => {
            try { await save(parseConfigText(text)); setMsg('Configuração salva.') } catch (e) { setMsg(`Erro: ${e.message}`) }
          }}>Salvar configuração</button>
          <span className="text-[12px] text-muted">{msg}</span>
        </div>
      ) : null}
    </section>
  )
}

