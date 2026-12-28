import { test } from 'node:test'
import assert from 'node:assert/strict'
import { aggregateValue, bySearchThen, passaValor, valorCard, filterAtas, filterItems, indexRecord, matchesPartner, matchesPriority, portfolioCounts, portfolioLabel, SORTS } from './filters.js'

const mk = (o) => indexRecord({
  tipo: 'contratacao', orgao: { nome: 'ORGAO A', esfera: 'F', cnpj: '00394460000141' },
  unidade: { uf: 'DF', municipio: 'Brasília', nome: 'UNIDADE' }, classificacao: { score: 30, faixa: 'baixa', ofertas: [], portfolio: ['transversal'] },
  ...o,
})

const items = [
  mk({ id: '1', objeto: 'Manutenção de switches Cisco', valor_estimado: 100, estagio: 'propostas_abertas',
    classificacao: { score: 88, faixa: 'alta', ofertas: ['Suporte multivendor Cisco'], portfolio: ['mvs'], termos: ['Cisco'] },
    data_publicacao: '2026-10-01T10:00', data_encerramento_proposta: '2026-11-20T10:00' }),
  mk({ id: '2', objeto: 'Aquisição de storage', valor_estimado: null, estagio: 'publicada',
    orgao: { nome: 'MUNICIPIO X', esfera: 'M', cnpj: '1' }, unidade: { uf: 'SP', municipio: 'Campinas' } }),
  mk({ id: '3', tipo: 'pca', objeto: 'Suporte a firewall', valor_estimado: 50, estagio: 'planejamento',
    classificacao: { score: 62, faixa: 'analisar', ofertas: [], portfolio: ['logo', 'mvs'] } }),
  mk({ id: '3', tipo: 'pca', objeto: 'duplicado', valor_estimado: 50 }),
]

test('busca por palavra ignora acentos e exige todas as palavras', () => {
  assert.deepEqual(filterItems(items, { q: 'manutencao CISCO' }).map((r) => r.id), ['1'])
  assert.deepEqual(filterItems(items, { q: 'switches storage' }), [])
})

test('busca com vírgula traz qualquer termo e ordena por quantidade de termos casados', () => {
  const r = filterItems(items, { q: 'storage, firewall, "switches cisco", manutenção' })
  assert.deepEqual(r.map((x) => x.id).sort(), ['1', '2', '3'])   // o 2º '3' (duplicado) não tem nenhum termo
  const ordered = [...r].sort(bySearchThen(SORTS.score))
  assert.equal(ordered[0].id, '1')                         // casou 2 termos: frase + manutenção
  assert.deepEqual(ordered[0]._casou, ['switches cisco', 'manutenção'])
  assert.deepEqual(filterItems(items, { q: 'storage, firewall', uf: 'SP' }).map((x) => x.id), ['2']) // combina com filtros
})

test('filtro de portfólio Tudo / Logo / MVS e contadores', () => {
  assert.deepEqual(filterItems(items, { portfolio: 'mvs' }).map((r) => r.id), ['1', '3'])
  assert.deepEqual(filterItems(items, { portfolio: 'logo' }).map((r) => r.id), ['3'])
  assert.equal(filterItems(items, { portfolio: 'tudo' }).length, 4)
  assert.deepEqual(portfolioCounts(items), { tudo: 4, logo: 1, mvs: 2 })
  assert.equal(portfolioLabel(['logo', 'mvs']), 'Logo IBM + MVS')
  assert.equal(portfolioLabel(['transversal']), 'Transversal')
})

test('filtros combinados', () => {
  assert.deepEqual(filterItems(items, { uf: 'DF', estagio: 'propostas_abertas' }).map((r) => r.id), ['1'])
  assert.deepEqual(filterItems(items, { oferta: 'Suporte multivendor Cisco', scoreMin: '80' }).map((r) => r.id), ['1'])
  assert.deepEqual(filterItems(items, { vmin: 60 }).map((r) => r.id), ['1', '2'])   // '2' não tem valor: continua
  assert.deepEqual(filterItems(items, { vmin: 60, ocultarSemValor: true }).map((r) => r.id), ['1'])
  assert.deepEqual(filterItems(items, { prazoAte: '2026-11-30' }).map((r) => r.id), ['1'])
  assert.deepEqual(filterItems(items, { foco: 'df_federal' }).map((r) => r.id), ['1', '3', '3'])
  assert.deepEqual(filterItems(items, { municipio: 'campinas' }).map((r) => r.id), ['2'])
})

test('valor agregado não duplica nem soma ausentes', () => {
  assert.deepEqual(aggregateValue(items), { total: 150, n: 2, duplicado: 0 })
})

test('valor agregado: PCA repetido (2026 e 2027) e edital republicado contam uma vez', () => {
  const org = { cnpj: '1', nome: 'X' }
  const v = aggregateValue([
    { id: 'p26', tipo: 'pca', orgao: org, objeto: 'Switch gerenciável 48 portas', valor_estimado: 100, ano: 2026 },
    { id: 'p27', tipo: 'pca', orgao: org, objeto: 'Switch gerenciável 48 portas', valor_estimado: 100, ano: 2027 },
    { id: 'c1', tipo: 'contratacao', orgao: org, objeto: 'Contratação de solução de TIC para expansão do data center corporativo', valor_estimado: 500 },
    { id: 'c2', tipo: 'contratacao', orgao: org, objeto: 'REABERTURA da contratação de solução de TIC para expansão do data center corporativo', valor_estimado: 500 },
    { id: 'c3', tipo: 'contratacao', orgao: org, objeto: 'Aquisição de firewall', valor_estimado: 500 },
    { id: 'a1', tipo: 'ata', orgao: org, objeto: 'Ata', compra: { valor: 999 } },
  ])
  assert.deepEqual(v, { total: 1100, n: 3, duplicado: 600 })
})

test('aderência mínima (80+/60+/40+), família e ordenação pela nota', () => {
  const rs = [
    mk({ id: 'a', objeto: 'x', classificacao: { score: 58, faixa: 'indireto', familias: ['seguranca'], portfolio: ['mvs'] } }),
    mk({ id: 'b', objeto: 'y', classificacao: { score: 91, faixa: 'alta', familias: ['networking', 'seguranca'], portfolio: ['mvs'] } }),
    mk({ id: 'c', objeto: 'z', classificacao: { score: 38, faixa: 'baixa', familias: ['ibm_logo'], portfolio: ['logo'] } }),
    mk({ id: 'd', objeto: 'w', classificacao: { score: 60, faixa: 'analisar', familias: ['networking'], portfolio: ['mvs'] } }),
    mk({ id: 'e', objeto: 'v', classificacao: { tls: false, score: null, faixa: null, portfolio: [] } }),
  ]
  assert.deepEqual(filterItems(rs, { scoreMin: '80' }).map((r) => r.id), ['b'])
  assert.deepEqual(filterItems(rs, { scoreMin: '60' }).map((r) => r.id), ['b', 'd'])
  assert.deepEqual(filterItems(rs, { scoreMin: '40' }).map((r) => r.id), ['a', 'b', 'd'])   // sem nota não entra
  assert.deepEqual(filterItems(rs, { familia: 'seguranca' }).map((r) => r.id), ['a', 'b'])
  assert.deepEqual([...rs].sort(SORTS.score).map((r) => r.id), ['b', 'd', 'a', 'c', 'e'])
  assert.deepEqual(filterAtas(rs.map((r) => ({ ...r, tipo: 'ata', vigencia_status: 'vigente' })), { scoreMin: '60' }).map((r) => r.id), ['b', 'd'])
})

test('órgãos prioritários por nome ou CNPJ', () => {
  assert.equal(matchesPriority(items[0], ['orgão a']), true)
  assert.equal(matchesPriority(items[0], ['00.394.460']), true)
  assert.equal(matchesPriority(items[1], ['orgão a']), false)
})

test('parceiros reconhecidos por palavra inteira', () => {
  const a = indexRecord({ fornecedores: [{ nome: 'O2 SOLUCOES LTDA' }], orgao: {}, unidade: {} })
  assert.deepEqual(matchesPartner(a, ['O2', 'G4F']), ['O2'])
  const b = indexRecord({ fornecedores: [{ nome: 'CO2 AMBIENTAL' }], orgao: {}, unidade: {} })
  assert.deepEqual(matchesPartner(b, ['O2']), [])
})

test('filtro de atas por vigência e adesão', () => {
  const atas = [
    indexRecord({ id: 'a', objeto: 'switch', vigencia_status: 'vigente', adesao_status: 'potencial_verificar', orgao: {}, unidade: {} }),
    indexRecord({ id: 'b', objeto: 'switch', vigencia_status: 'encerrada', adesao_status: 'encerrada', orgao: {}, unidade: {} }),
    indexRecord({ id: 'c', objeto: 'switch', vigencia_status: 'vence_em_breve', adesao_status: 'nao_determinada', orgao: {}, unidade: {} }),
  ]
  assert.deepEqual(filterAtas(atas, { vigencia: 'vigentes' }).map((a) => a.id), ['a', 'c'])
  assert.deepEqual(filterAtas(atas, { vigencia: 'vence_em_breve' }).map((a) => a.id), ['c'])
  assert.deepEqual(filterAtas(atas, { adesao: 'potencial_verificar' }).map((a) => a.id), ['a'])
})

test('valor mínimo: usa o valor do card; sem valor continua, a menos de "Ocultar sem valor"', () => {
  const rs = [
    mk({ id: 'barato', objeto: 'Switch 8 portas', valor_estimado: 2380 }),
    mk({ id: 'caro', objeto: 'Switches core', valor_estimado: 56_000_000 }),
    mk({ id: 'homologado', objeto: 'Firewall', valor_estimado: null, valor_homologado: 20000 }),
    mk({ id: 'sigiloso', objeto: 'Storage', valor_estimado: null }),
  ]
  assert.equal(valorCard(rs[2]), 20000)
  assert.deepEqual(filterItems(rs, { vmin: 10000 }).map((r) => r.id), ['caro', 'homologado', 'sigiloso'])
  assert.deepEqual(filterItems(rs, { vmin: 10000, ocultarSemValor: true }).map((r) => r.id), ['caro', 'homologado'])
  const atas = [
    indexRecord({ id: 'a1', tipo: 'ata', objeto: 'x', vigencia_status: 'vigente', compra: { valor: 0 }, orgao: {}, unidade: {} }),
    indexRecord({ id: 'a2', tipo: 'ata', objeto: 'y', vigencia_status: 'vigente', compra: { valor: 50000 }, orgao: {}, unidade: {} }),
  ]
  assert.deepEqual(filterAtas(atas, { vmin: 10000 }).map((a) => a.id), ['a1', 'a2'])
  assert.deepEqual(filterAtas(atas, { ocultarSemValor: true }).map((a) => a.id), ['a2'])
  assert.equal(passaValor(rs[0], {}), true)
})

test('região: nacional, DF + federais e as 5 regiões pela UF', () => {
  const rs = [
    mk({ id: 'sp', objeto: 'a', unidade: { uf: 'SP' }, orgao: { esfera: 'E' } }),
    mk({ id: 'rs', objeto: 'b', unidade: { uf: 'RS' }, orgao: { esfera: 'M' } }),
    mk({ id: 'df', objeto: 'c', unidade: { uf: 'DF' }, orgao: { esfera: 'E' } }),
    mk({ id: 'fed', objeto: 'd', unidade: { uf: 'PA' }, orgao: { esfera: 'F' } }),
  ]
  const ids = (foco) => filterItems(rs, { foco }).map((r) => r.id)
  assert.deepEqual(ids(''), ['sp', 'rs', 'df', 'fed'])
  assert.deepEqual(ids('df_federal'), ['df', 'fed'])
  assert.deepEqual(ids('sudeste'), ['sp'])
  assert.deepEqual(ids('sul'), ['rs'])
  assert.deepEqual(ids('norte'), ['fed'])
  assert.deepEqual(ids('centro_oeste'), ['df'])
  assert.deepEqual(ids('nordeste'), [])
})

test('filtros de atestado e território', async () => {
  const { passaAtestado, passaTerritorio, territorioOpts, SEM_TERRITORIO } = await import('./filters.js')
  const at = { classificacao: { atestados: { nivel: 'atende' }, territorio: { bsb: 'Ana Souza', renovacao: 'Bruno Lima' } } }
  const px = { classificacao: { atestados: { nivel: 'proximo' }, territorio: null } }
  const nada = { classificacao: {} }
  assert.equal(passaAtestado(at, 'atende'), true)
  assert.equal(passaAtestado(px, 'atende'), false)
  assert.equal(passaAtestado(px, 'proximo'), true)
  assert.equal(passaAtestado(at, 'algum') && passaAtestado(px, 'algum'), true)
  assert.equal(passaAtestado(nada, 'algum'), false)
  assert.equal(passaAtestado(nada, 'nenhum'), true)
  assert.equal(passaTerritorio(at, 'Ana Souza'), true)
  assert.equal(passaTerritorio(at, 'Bruno Lima'), true)
  assert.equal(passaTerritorio(px, 'Ana Souza'), false)
  assert.equal(passaTerritorio(px, SEM_TERRITORIO), true)
  // só renovação, sem vendedor BSB: também é SEM DONO; sem base de territórios (campo ausente), não marca
  assert.equal(passaTerritorio({ classificacao: { territorio: { renovacao: 'Bruno Lima' } } }, SEM_TERRITORIO), true)
  assert.equal(passaTerritorio({ classificacao: {} }, SEM_TERRITORIO), false)
  assert.equal(passaTerritorio(at, SEM_TERRITORIO), false)
  const o = territorioOpts({ lookups: { territorios: ['Ana Souza', 'Bruno Lima'] } }, 'ana souza')
  assert.equal(o[0].label, 'Meu território (Ana Souza)')
  assert.equal(o.at(-1).value, SEM_TERRITORIO)
  assert.equal(o.at(-1).label, '(SEM DONO)')
})

// ---------------------------------------------------------------- filtro SOC
import { buscaSalvavel, isSoc, isSoSoc, passaSoc, semSoSoc, socMotivo } from './filters.js'

const soc = (extra) => ({ soc: true, soc_termos: ['SIEM', 'Centro de operações de segurança'], soc_trecho: '…operação de SIEM…', ...extra })
const registros = [
  mk({ id: 'tls', objeto: 'Suporte Cisco', classificacao: { score: 90, ofertas: ['Suporte Cisco'], portfolio: ['mvs'], termos: ['Cisco'], soc: false, so_soc: false } }),
  mk({ id: 'tls-soc', objeto: 'Suporte Cisco com SOC', classificacao: { score: 80, ofertas: ['Suporte Cisco'], portfolio: ['mvs'], ...soc({ so_soc: false }) } }),
  mk({ id: 'so-soc', objeto: 'Serviços de Centro de Operações de Segurança', classificacao: { score: null, portfolio: [], tls: false, ...soc({ so_soc: true }) } }),
  mk({ id: 'so-soc-ata', tipo: 'ata', objeto: 'Registro de preços de SIEM', vigencia_status: 'vigente', classificacao: { score: null, portfolio: [], ...soc({ so_soc: true }) } }),
  mk({ id: 'antigo', objeto: 'Registro sem a marca (coleta anterior)', classificacao: { score: 70, portfolio: ['logo'] } }),
]

test('SOC: marcas da classificação', () => {
  assert.deepEqual(registros.map(isSoc), [false, true, true, true, false])
  assert.deepEqual(registros.map(isSoSoc), [false, false, true, true, false])
  assert.equal(isSoc({}), false)
  assert.equal(isSoc(undefined), false)
})

test('SOC desligado: registro só-SOC não aparece em listas nem contadores', () => {
  const f = { portfolio: 'tudo' }
  assert.deepEqual(filterItems(registros, f).map((r) => r.id), ['tls', 'tls-soc', 'antigo'])
  assert.deepEqual(filterItems(registros, { ...f, soc: false }).map((r) => r.id), ['tls', 'tls-soc', 'antigo'])
  assert.deepEqual(portfolioCounts(filterItems(registros, f)), { tudo: 3, logo: 1, mvs: 2 })   // igual a antes do filtro SOC
  assert.deepEqual(filterAtas(registros, { portfolio: 'tudo' }).map((r) => r.id), ['tls', 'tls-soc', 'antigo'])
  assert.deepEqual(semSoSoc(registros).map((r) => r.id), ['tls', 'tls-soc', 'antigo'])
})

test('SOC ligado: só registros SOC (com ou sem oferta TLS), em oportunidades e atas', () => {
  const f = { portfolio: 'tudo', soc: true }
  assert.deepEqual(filterItems(registros, f).map((r) => r.id), ['tls-soc', 'so-soc', 'so-soc-ata'])
  assert.deepEqual(filterAtas(registros, f).map((r) => r.id), ['tls-soc', 'so-soc', 'so-soc-ata'])
})

test('SOC combina com os outros filtros e com a busca', () => {
  const f = { portfolio: 'tudo', soc: true }
  assert.deepEqual(filterItems(registros, { ...f, portfolio: 'mvs' }).map((r) => r.id), ['tls-soc'])
  assert.deepEqual(filterItems(registros, { ...f, q: 'siem' }).map((r) => r.id), ['tls-soc', 'so-soc', 'so-soc-ata'])   // termos do SOC entram na busca
  assert.deepEqual(filterItems(registros, { ...f, q: 'cisco' }).map((r) => r.id), ['tls-soc'])
  assert.deepEqual(filterItems(registros, { ...f, tipo: 'ata' }).map((r) => r.id), ['so-soc-ata'])
})

test('SOC: passaSoc tolera filtros antigos sem a chave', () => {
  assert.equal(passaSoc(registros[2], {}), false)
  assert.equal(passaSoc(registros[2], undefined), false)
  assert.equal(passaSoc(registros[0], {}), true)
  assert.equal(passaSoc(registros[2], { soc: true }), true)
})

test('SOC: por que é SOC', () => {
  assert.deepEqual(socMotivo(registros[2]), { termos: ['SIEM', 'Centro de operações de segurança'], trecho: '…operação de SIEM…' })
  assert.equal(socMotivo(registros[0]), null)
  assert.deepEqual(socMotivo({ classificacao: { soc: true } }), { termos: [], trecho: '' })
})

test('SOC: o filtro entra nas buscas salvas (com ou sem palavra-chave)', () => {
  assert.equal(buscaSalvavel({ q: '', soc: false }), false)
  assert.equal(buscaSalvavel({ q: '  ', soc: false }), false)
  assert.equal(buscaSalvavel({ q: 'firewall' }), true)
  assert.equal(buscaSalvavel({ q: '', soc: true }), true)
  // a busca salva guarda o objeto de filtros inteiro: reaplicar devolve o mesmo resultado
  const salva = JSON.parse(JSON.stringify({ nome: 'SOC DF', filtros: { q: '', portfolio: 'tudo', soc: true, uf: 'DF' } }))
  assert.deepEqual(filterItems(registros, salva.filtros).map((r) => r.id), ['tls-soc', 'so-soc', 'so-soc-ata'])
})

// ---- tela do filtro SOC: selo, contadores dos atalhos, busca salva, destaque e fonte ----
import { buscaTemSoc, contagemAtalhos, FILTROS_ATALHO, filtrosAtivos, socBadgeKind, socFontes, socTermosDestaque } from './filters.js'
import { highlightParts } from './highlight.js'

test('SOC: selo do card — cheio com oferta TLS, tracejado só-SOC, nenhum sem SOC', () => {
  assert.deepEqual(registros.map(socBadgeKind), [null, 'soc', 'so_soc', 'so_soc', null])
  assert.equal(socBadgeKind(undefined), null)
})

test('SOC: contadores dos atalhos respeitam os outros filtros e não contam só-SOC com o atalho desligado', () => {
  const f = { portfolio: 'tudo' }
  assert.equal(contagemAtalhos(filterItems, registros, f, {}).soc, 3)             // tls-soc, so-soc, so-soc-ata
  assert.equal(contagemAtalhos(filterItems, registros, { ...f, tipo: 'ata' }, {}).soc, 1)
  assert.equal(contagemAtalhos(filterItems, registros, { ...f, portfolio: 'mvs' }, {}).soc, 1)   // só tls-soc é MVS
  assert.equal(contagemAtalhos(filterItems, registros, { ...f, q: 'inexistente-xyz' }, {}).soc, 0)
  // ligado = o mesmo total que a lista mostra
  assert.equal(contagemAtalhos(filterItems, registros, { ...f, soc: true }, {}).soc, filterItems(registros, { ...f, soc: true }).length)
  const ctx = { isFav: (id) => id === 'tls', priorityOrgs: [] }
  assert.equal(contagemAtalhos(filterItems, registros, f, ctx).favoritos, 1)
  assert.equal(contagemAtalhos(filterAtas, registros, f, ctx).soc, 3)
})

test('SOC: busca salva com SOC ligado ganha selo; as demais não', () => {
  assert.equal(buscaTemSoc({ nome: 'x', filtros: { q: '', soc: true } }), true)
  assert.equal(buscaTemSoc({ nome: 'x', filtros: { q: 'cisco', soc: false } }), false)
  assert.equal(buscaTemSoc({ nome: 'antiga', filtros: { q: 'cisco' } }), false)
  assert.equal(buscaTemSoc({}), false)
})

test('SOC: destaque cobre rótulo no singular e o que vem entre parênteses', () => {
  const t = socTermosDestaque(['Serviços gerenciados de segurança', 'MDR (detecção e resposta gerenciada)', 'SIEM'])
  const marcado = (txt) => highlightParts(txt, t).filter((p) => p.hit).map((p) => p.text)
  assert.deepEqual(marcado('contratar serviço gerenciado de segurança com SIEM'), ['serviço gerenciado de segurança', 'SIEM'])
  assert.deepEqual(marcado('serviços gerenciados de segurança'), ['serviços gerenciados de segurança'])
  assert.deepEqual(marcado('MDR 24x7 e detecção e resposta gerenciada'), ['MDR', 'detecção e resposta gerenciada'])
  assert.deepEqual(socTermosDestaque([]), [])
})

test('SOC: fonte do termo — objeto, itens (quantos) e informação complementar', () => {
  const r = { objeto: 'Contratação de SIEM', info_complementar: 'Inclui centro de operações de segurança',
    itens: [{ descricao: 'Licença SIEM' }, { descricao: 'Switch' }, { descricao: 'Coletor de SIEM' }] }
  assert.deepEqual(socFontes(r, ['SIEM']), { objeto: true, itens: 2, info: false })
  assert.deepEqual(socFontes(r, ['Centro de operações de segurança']), { objeto: false, itens: 0, info: true })
  assert.deepEqual(socFontes({ objeto: 'x', info_complementar: 'x' }, ['SIEM']), { objeto: false, itens: 0, info: false })
  assert.deepEqual(socFontes({ objeto: 'SIEM', info_complementar: 'SIEM' }, ['SIEM']), { objeto: true, itens: 0, info: false })  // info igual ao objeto não duplica
  assert.deepEqual(socFontes(undefined, ['SIEM']), { objeto: false, itens: 0, info: false })
})

test('filtros ativos: os atalhos (SOC, prioritários, favoritos) não entram em "Mais filtros (N)"', () => {
  const vazio = { q: '', portfolio: 'tudo', uf: '', soc: false, prioritarios: false, favoritos: false, ocultarSemValor: false }
  assert.equal(filtrosAtivos({ ...vazio, soc: true, prioritarios: true, favoritos: true }, vazio, FILTROS_ATALHO), 0)
  assert.equal(filtrosAtivos({ ...vazio, soc: true, uf: 'SP' }, vazio, FILTROS_ATALHO), 1)
  assert.equal(filtrosAtivos({ ...vazio, soc: true, uf: 'SP' }, vazio), 2)                       // com atalhos: o total de "limpar filtros"
  assert.equal(filtrosAtivos({ ...vazio, portfolio: 'mvs' }, vazio, FILTROS_ATALHO), 1)          // portfólio ≠ tudo conta no contador
  assert.equal(filtrosAtivos({ ...vazio, portfolio: 'mvs', soc: true }, vazio, [...FILTROS_ATALHO, 'portfolio']), 0)  // mas não habilita "limpar outros filtros"
})

test('filtros ativos: ata começa em "vigentes"; só conta quando muda (inclusive para "Todas")', () => {
  const vazio = { q: '', portfolio: 'tudo', vigencia: 'vigentes', adesao: '', soc: false }
  assert.equal(filtrosAtivos({ ...vazio, soc: true }, vazio, FILTROS_ATALHO), 0)                 // só SOC: nada para limpar
  assert.equal(filtrosAtivos({ ...vazio, soc: true, vigencia: '' }, vazio, FILTROS_ATALHO), 1)   // "Todas" é mudança
  assert.equal(filtrosAtivos({ ...vazio, soc: true, vigencia: 'vencidas', adesao: 'sim' }, vazio, FILTROS_ATALHO), 2)
  assert.equal(filtrosAtivos({ ...vazio, filtroAntigo: 'x', outroBool: true }, vazio), 2)        // chave fora do padrão (busca salva antiga)
})
