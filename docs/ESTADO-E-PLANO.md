# Radar TLS: estado e plano (atualizado em 31/12/2026)

O João pediu, em 23/12/2026, para terminar o filtro SOC e parar. Em 28/12/2026 ele retomou o Radar com a **Análise de Compras** (preparar 2027). Este documento diz onde o trabalho está e o que vem a seguir.

## Estado

**Filtro SOC (PR #13, branch `feat/filtro-soc`): entregue na `main` em 24/12/2026.**
- Chip "SOC" com contador em Oportunidades e Atas, busca salva com SOC, selos no card e bloco "Por que é SOC" no detalhe.
- Detector em `collector/radar/soc.py`, usado na coleta de contratações, atas, contratos e PCA.
- A marca SOC fica dentro de `classificacao`: vai só ao Supabase, nunca à branch `data`. Registros só-SOC aparecem só com o chip ligado e ficam fora dos KPIs e do CRM automático.
- Nos 13.831 registros já coletados, 43 são SOC.
- Testes:
  - pytest: 247 passaram e 31 foram ignorados (com os dados reais: 248 e 30).
  - Web: 50 passaram; o build passou.
  - Playwright: 46 de 46.
  - CI do commit `1b5e9b3`: os 4 jobs passaram (collector-tests, web, source-probe, pipeline-e2e).
- Revisão: aprovado pelo Revisor, pelo Auditor de Segurança e pelo Auditor de Qualidade (nota 8,0). Nenhum item bloqueia; o que pediram foi corrigido nos commits `d35159b` e `c8b51e2`.
- A descrição do PR no GitHub é de antes das últimas rodadas. Os números acima são os atuais.
- Merge feito pelo João (23/12/2026), depois do CI verde e das auditorias aprovadas. A coleta automática (11:07 e 18:07 de Brasília) passa a usar o código novo.

**CRM automático mais enxuto e motivo do lixo (PR #14): na `main` em 28/12/2026.**
- O CRM automático só recebe edital publicado ou com propostas abertas (prazo ainda valendo, em hora de Brasília) e PCA (`crm_automatico.estagios`).
- Jogar no lixo pede o motivo (`crm.motivo_lixo`); o painel do lixo resume os motivos. As 40 automáticas de julgamento/contrato que ninguém tinha tocado foram para o lixo com o motivo da regra.
- O PR não passou pelo Revisor nem pelos auditores. Revisão posterior de qualidade e segurança: prazo comparado em UTC (corrigido para hora de Brasília), CSV do CRM sem proteção contra fórmula em texto livre (corrigido) e janela do motivo sem Esc/foco (corrigido). Correções no PR #15, na `main` desde 31/12/2026 (merge pedido pelo João).

**Análise de Compras (PRs #16, #17, #18 e #20): na `main` desde 31/12/2026 (merge pedido pelo João).** A tela entrou no PR seguinte (abaixo). Gravação semanal dos planos (`PLANOS_GRAVAR`), bucket privado (`PLANOS_BUCKET`) e carga gravando o histórico de SOC continuam desligados até o ok do João.

**Tela da Análise de Compras: em revisão (31/12/2026).** O João pediu a tela no mesmo dia, a partir do rascunho v2 que ele aprovou em 28/12, sem esperar o Figma. Entrada com as três visões, lista com filtros e Exportar Excel, e página do órgão com Documentos, Análise geral, Aderência TLS, Compras de SOC e No Radar. Ficou para depois: cadastro manual de link pelo administrador e "Baixar cópia" (depende do bucket privado, que espera o ok).

**Análise de Compras, PR 1 (base, sem tela).**
- `collector/radar/analise.py` monta uma linha por órgão: contas da carteira com CNPJ + `config/orgaos_relevantes.yml` (decisão do João, 28/12/2026).
- Vendedor pela conta, senão pela UF (marcado "via UF"), senão (SEM DONO).
- Situação de cada documento (PCA, PDTI, PDTIC/PTIC, PETI): Encontrado, Vencido (vigência termina antes de 2027), Não localizado, Coleta bloqueada ou Não verificado (fora da rodada de coleta). O PCA 2027 também conta como encontrado quando o Radar já tem itens dele no PNCP.
- O resultado vai ao Supabase (`radar_export`, nome `analise`), nunca à branch `data` nem ao GitHub Pages.
- Tabela `public.planos_ti_docs` criada em produção em 28/12/2026 (vazia, com RLS; aprovado pelo João). SQL em [supabase-analise.sql](supabase-analise.sql).
- `web/src/lib/analise.js`: totais por vendedor, UF e órgão e filtros da lista. **A tela ainda não existe:** espera o Figma e a aprovação do João.

**Análise de Compras, PR 2 (coleta dos planos): em revisão, empilhado sobre o PR 1.**
- `config/planos_ti.yml`: os 32 órgãos da pesquisa, com URL e confiança exatamente como na pesquisa (`ok`, `busca` = 🔎, `falhou`) e o modo (índice, documento, manual, sem fonte, bloqueado).
- `collector/radar/planos.py` + `python -m radar planos`: coleta leve. Sem `--gravar`, só valida e mostra o resultado.
- Workflow semanal `planos-ti.yml`, separado da coleta diária. Hoje ele só valida. Para gravar em `planos_ti_docs`, é preciso a variável `PLANOS_GRAVAR = true` ou o disparo manual com "gravar"; para guardar cópias, a variável `PLANOS_BUCKET` (bucket privado). As duas dependem do ok do João.
- URL 🔎 não gera linha ao gravar: primeiro valida, depois vira `conf: ok` no arquivo.
- Decisão do João (28/12/2026): captcha embutido numa página que veio completa não é bloqueio (vira aviso no relatório); só a tela de desafio, sem o conteúdo, marca "Coleta bloqueada".

**Análise de Compras, PR 3 (leitura por regras): em revisão, empilhado sobre o PR 2.**
- `collector/radar/leitura.py` + `config/analise_regras.yml`: lê o PDF (pypdf, sem OCR) e tira prioridades de TI, iniciativas, orçamento (só trechos com R$) e prazos do ano-alvo. Cada ponto é um trecho literal com a página; sem trecho, não há ponto. `metodo: "regras"`, nunca "IA".
- Aderência TLS com a base de ofertas privada: Forte (termo exato), Média (marca + serviço), Fraca (só família), com trecho, página e termos para destacar. Exclusão global marca "possível falso positivo".
- `python -m radar ler-plano` (arquivo local ou `--url` com a coleta leve). No PR, o Actions lê dois planos públicos sem a base de ofertas, para conferir as regras em documento real.
- Resultado na tabela nova `planos_ti_analises` (decisão do João, 29/12/2026; criada em produção vazia, com RLS: só leitura com login, só o robô grava; `docs/supabase-analise-leitura.sql`). Uma linha por órgão e tipo, ligada ao link e ao sha256 do arquivo; relê só quando o link, o ano-alvo, as regras ou a base de ofertas mudam.
- A leitura roda dentro da coleta semanal com `--gravar` (ainda desligada: `PLANOS_GRAVAR`). O log só mostra órgão, tipo e contagens.
- O export leva a leitura para `analise.json` (Supabase, com login), dentro de cada documento (`docs.<tipo>.leitura`), só quando foi feita sobre o mesmo link exibido.
- Achado de segurança (anterior a este trabalho, não alterado): o padrão do Supabase concede TRUNCATE/TRIGGER/REFERENCES (e, em algumas tabelas, também ao `anon`) que o RLS não cobre. Não há caminho pela API do site para TRUNCATE. Decisão do João (29/12/2026): deixar como está (só a tabela nova ficou restrita a leitura).

## Plano (numeração de 28/12/2026)

PRs pequenos, CI verde e revisão de qualidade e segurança antes da entrega. O merge é do João. Tela nova passa pelo Figma e pela aprovação do João antes do código.

0. **Revisão do PR #14:** feita (acima). Correções no PR #15 (na `main`).
1. **Base e visões:** a base está no PR 1. As telas (entrada com as três visões, lista de órgãos, página do órgão, estados vazios e cadastro manual) entram depois da aprovação do desenho.
2. **Coleta dos planos:**
   - `config/planos_ti.yml` com a página-índice de cada órgão; primeira rodada só com os 32 órgãos da pesquisa.
   - Job semanal, separado da coleta de 2 vezes por dia: link oficial, data, vigência e cópia no Storage privado do Supabase (só a versão vigente, até 25 MB por arquivo; o bucket precisa do ok do João).
   - URLs marcadas com 🔎 em [pesquisa-fontes-planos-ti.md](pesquisa-fontes-planos-ti.md) são validadas antes de entrar.
   - Coleta leve: robots.txt respeitado; captcha, 403 ou bloqueio param a coleta do órgão e o marcam como "Coleta bloqueada" (manual). Não se contorna.
3. **Análises por regras (sem IA paga):** prioridades de TI, iniciativas, orçamento e prazos para 2027, e aderência ao portfólio TLS (Forte / Média / Fraca). Cada ponto traz trecho, documento e página; sem trecho, o ponto não aparece. A aderência é comercial: só no Supabase.
4. **Histórico de SOC e classes de PCA (PR #19, na `main` desde 29/12/2026):**
   - Comando `soc-historico` e workflow manual "Histórico de SOC" (API de dados abertos do Compras.gov.br; o detector de SOC confirma). Gravar na base depende do ok do João (em 29/12: "Ainda não").
   - `probe --pca`: a amostra por `/v1/pca/atualizacao` falhou (HTTP 500 o dia todo), então o probe passou a ler também o CSV do PCA de cada órgão relevante. Nos 15 órgãos com PCA publicado, os itens de SOC caíram nas classes 162 (gerenciamento em TIC) e 173 (consultoria em TIC), que entraram em `fontes.yml`. O volume delas na coleta ainda não foi medido.

## Decisões do João (28/12/2026)

- Análise por regras, sem IA paga.
- Universo da Análise: carteira com CNPJ + órgãos relevantes, com "Não verificado" fora da rodada de coleta.
- Primeira rodada de coleta: só os 32 órgãos da pesquisa.
- Nenhum pedido LAI sem ok do João. Órgão sem plano público fica "Não localizado".
- Cópia dos documentos no Storage privado: só a versão vigente, até 25 MB por arquivo (bucket no PR 2, com ok).
- Telas: o rascunho (fora do repositório) é atualizado com os ajustes combinados e vai ao Figma para aprovação.
- Lista de termos SOC: continua pública no código. Os termos são públicos; o que é privado é a classificação TLS.

## Regras que continuam valendo

- O repositório e a branch `data` são públicos e só têm dados públicos do PNCP.
- Ofertas, portfólio TLS, classificação, aderência e tudo o que é comercial ficam no Supabase, atrás do login.
- Testes e CI usam a base sintética.
- Credenciais ou acessos novos, mudanças no Supabase de produção ou qualquer custo: pedir ao João.
- O rascunho das telas e qualquer dado fictício ficam fora do repositório.
