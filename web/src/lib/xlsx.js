// Planilha Excel (.xlsx) gerada no navegador: nada sai do computador de quem exporta.
// Formato OOXML mínimo (uma aba, texto/número/data, cabeçalho em negrito e congelado, filtro).
// O zip é feito com fflate (carregado só na hora de exportar).

const esc = (s) => String(s).replace(/[&<>"]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[ch])
  // caracteres de controle não são aceitos no XML
  // eslint-disable-next-line no-control-regex
  .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '')

export function colRef(n) {   // 0 -> A, 25 -> Z, 26 -> AA
  let s = ''
  for (let i = n + 1; i > 0; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + ((i - 1) % 26)) + s
  return s
}

// datas: número de série do Excel (dias desde 1899-12-30), formato dd/mm/aaaa
const serial = (iso) => {
  const d = new Date(`${String(iso).slice(0, 10)}T00:00:00Z`)
  return Number.isNaN(d.getTime()) ? null : d.getTime() / 86400000 + 25569
}

function celula(v, ref, tipo) {
  if (v == null || v === '') return ''
  if (tipo === 'data') {
    const n = serial(v)
    return n == null ? '' : `<c r="${ref}" s="2"><v>${n}</v></c>`
  }
  if (tipo === 'moeda' || typeof v === 'number') {
    const n = Number(v)
    if (!Number.isFinite(n)) return ''
    return `<c r="${ref}"${tipo === 'moeda' ? ' s="3"' : ''}><v>${n}</v></c>`
  }
  return `<c r="${ref}" t="inlineStr"><is><t xml:space="preserve">${esc(String(v).slice(0, 32000))}</t></is></c>`
}

/** colunas: [{ titulo, valor: (linha) => any, tipo?: 'texto'|'numero'|'moeda'|'data', largura? }] */
export function planilhaXML(linhas, colunas) {
  const ult = colRef(colunas.length - 1)
  const cab = `<row r="1">${colunas.map((c, i) => `<c r="${colRef(i)}1" t="inlineStr" s="1"><is><t>${esc(c.titulo)}</t></is></c>`).join('')}</row>`
  const corpo = linhas.map((l, k) => `<row r="${k + 2}">${colunas.map((c, i) => celula(c.valor(l), `${colRef(i)}${k + 2}`, c.tipo)).join('')}</row>`).join('')
  const larg = colunas.map((c, i) => `<col min="${i + 1}" max="${i + 1}" width="${c.largura || 16}" customWidth="1"/>`).join('')
  return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    + '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
    + `<cols>${larg}</cols><sheetData>${cab}${corpo}</sheetData>`
    + `<autoFilter ref="A1:${ult}${Math.max(1, linhas.length + 1)}"/></worksheet>`
}

const ESTILOS = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
  + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
  + '<numFmts count="2"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/><numFmt numFmtId="165" formatCode="&quot;R$&quot; #,##0.00"/></numFmts>'
  + '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
  + '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
  + '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
  + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
  + '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
  + '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
  + '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
  + '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
  + '</styleSheet>'

export function arquivosXlsx(linhas, colunas, aba = 'Oportunidades') {
  const nome = esc(aba.replace(/[\\/?*[\]:]/g, ' ').slice(0, 31))
  return {
    '[Content_Types].xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
      + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      + '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
      + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
    '_rels/.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
    'xl/workbook.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
      + `<sheets><sheet name="${nome}" sheetId="1" r:id="rId1"/></sheets>`
      + `<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'${nome}'!$A$1:$${colRef(colunas.length - 1)}$${linhas.length + 1}</definedName></definedNames></workbook>`,
    'xl/_rels/workbook.xml.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
      + '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
    'xl/styles.xml': ESTILOS,
    'xl/worksheets/sheet1.xml': planilhaXML(linhas, colunas),
  }
}

export async function baixarXlsx(nomeArquivo, linhas, colunas, aba) {
  const { zipSync, strToU8 } = await import('fflate')
  const arq = arquivosXlsx(linhas, colunas, aba)
  const zip = zipSync(Object.fromEntries(Object.entries(arq).map(([k, v]) => [k, strToU8(v)])), { level: 6 })
  const blob = new Blob([zip], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: nomeArquivo })
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
