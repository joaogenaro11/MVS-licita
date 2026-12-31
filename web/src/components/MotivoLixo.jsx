import { useCallback, useRef, useState } from 'react'
import { MOTIVOS_LIXO } from '../lib/crm.js'
import { inputCls } from './ui.jsx'

/** Pergunta o motivo antes de jogar no lixo. Uso: const [dialogo, pedirMotivo] = useMotivoLixo();
 *  const motivo = await pedirMotivo(n)  // null = cancelou */
export function useMotivoLixo() {
  const [pedido, setPedido] = useState(null)   // { n }
  const resolver = useRef(null)
  const pedirMotivo = useCallback((n = 1) => new Promise((res) => { resolver.current = res; setPedido({ n }) }), [])
  const fechar = (valor) => { setPedido(null); resolver.current?.(valor); resolver.current = null }
  const dialogo = pedido ? <MotivoLixoDialog n={pedido.n} onConfirmar={fechar} onCancelar={() => fechar(null)} /> : null
  return [dialogo, pedirMotivo]
}

function MotivoLixoDialog({ n, onConfirmar, onCancelar }) {
  const [escolha, setEscolha] = useState('')
  const [outro, setOutro] = useState('')
  const motivo = escolha === 'outro' ? outro.trim() : escolha
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onCancelar}
      onKeyDown={(e) => { if (e.key === 'Escape') onCancelar() }}>
      <form role="alertdialog" aria-modal="true" aria-label="Por que vai para o lixo" className="flex w-full max-w-md flex-col gap-3 bg-white p-5 shadow-xl"
        onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => { e.preventDefault(); if (motivo) onConfirmar(motivo.slice(0, 200)) }}>
        <h3 className="text-[15px] font-semibold">Por que {n > 1 ? `estas ${n} oportunidades vão` : 'vai'} para o lixo?</h3>
        <p className="text-[12px] text-muted">O motivo ajuda a ajustar o que entra sozinho no CRM. Dá para tirar do lixo depois.</p>
        <div className="flex flex-col gap-1.5 text-[13px]">
          {MOTIVOS_LIXO.map((m) => (
            <label key={m} className="flex items-center gap-2">
              <input type="radio" name="motivo-lixo" value={m} checked={escolha === m} onChange={() => setEscolha(m)} autoFocus={m === MOTIVOS_LIXO[0]} /> {m}
            </label>
          ))}
          <label className="flex items-center gap-2">
            <input type="radio" name="motivo-lixo" value="outro" checked={escolha === 'outro'} onChange={() => setEscolha('outro')} /> Outro:
            <input className={`${inputCls} h-8`} maxLength={200} placeholder="descreva" value={outro} aria-label="Outro motivo"
              onFocus={() => setEscolha('outro')} onChange={(e) => setOutro(e.target.value)} />
          </label>
        </div>
        <div className="flex justify-end gap-3">
          <button type="button" className="px-3 py-1.5 text-[13px] text-brand hover:underline" onClick={onCancelar}>Cancelar</button>
          <button type="submit" disabled={!motivo} className="bg-[#da1e28] px-4 py-1.5 text-[13px] text-white hover:bg-[#a2191f] disabled:opacity-40">Jogar no lixo</button>
        </div>
      </form>
    </div>
  )
}
