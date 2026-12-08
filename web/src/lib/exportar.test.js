import { test } from 'node:test'
import assert from 'node:assert/strict'
import { colRef, planilhaXML, arquivosXlsx } from './xlsx.js'
import { colunasOportunidades, vendedor } from './exportar.js'

const loc = { origin: 'https://exemplo', pathname: '/radar/' }

test('referências de coluna do Excel', () => {
  assert.deepEqual([0, 25, 26, 27, 51, 52, 701, 702].map(colRef), ['A', 'Z', 'AA', 'AB', 'AZ', 'BA', 'ZZ', 'AAA'])
})

test('planilha: texto escapado, número, moeda e data no formato do Excel', () => {
  const xml = planilhaXML([{ t: 'A & B <c> "d"\u0001', n: 85, v: 1500.5, d: '2026-12-08T10:00:00' }], [
    { titulo: 'Texto', valor: (l) => l.t }, { titulo: 'N', valor: (l) => l.n, tipo: 'numero' },
    { titulo: 'Valor', valor: (l) => l.v, tipo: 'moeda' }, { titulo: 'Data', valor: (l) => l.d, tipo: 'data' },
    { titulo: 'Vazio', valor: () => null }])
  assert.match(xml, /A &amp; B &lt;c&gt; &quot;d&quot;</)
  assert.doesNotMatch(xml, /\u0001/)
  assert.match(xml, /<c r="B2"><v>85<\/v><\/c>/)
  assert.match(xml, /<c r="C2" s="3"><v>1500.5<\/v><\/c>/)
  assert.match(xml, /<c r="D2" s="2"><v>46364<\/v><\/c>/)        // 08/12/2026
  assert.match(xml, /<autoFilter ref="A1:E2"\/>/)
  assert.ok(!xml.includes('r="E2"'))
  const arq = arquivosXlsx([], [{ titulo: 'x', valor: () => 1 }], 'Aba/com:caracteres')
  assert.ok(arq['xl/workbook.xml'].includes('name="Aba com caracteres"'))
})

test('colunas das oportunidades: vendedor, SEM DONO, pela UF e link do Radar', () => {
  const r = { id: '1/2', tipo: 'contratacao', objeto: 'x', orgao: { nome: 'O', esfera: 'F' }, unidade: { uf: 'DF' },
    valor_estimado: 10, classificacao: { score: 90, faixa: 'alta', territorio: { bsb: 'V', via: 'uf', uf: 'DF' }, atestados: { nivel: 'atende', lista: [{ nivel: 'atende', titulo: 'T' }] } } }
  const cols = colunasOportunidades({ loc })
  const val = (t) => cols.find((c) => c.titulo === t).valor(r)
  assert.equal(val('Faixa'), 'Alta prioridade')
  assert.equal(val('Vendedor (território)'), 'V (pela UF DF)')
  assert.equal(val('Atestados que casaram'), 'Atende: T')
  assert.equal(val('Link no Radar'), 'https://exemplo/radar/#/oportunidades?id=1%2F2')
  assert.equal(vendedor({ classificacao: { territorio: null } }), '(SEM DONO)')
  assert.equal(vendedor({ classificacao: {} }), null)
})
