# Changelog

Todas as alterações notáveis neste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Adicionado

- Testes da política de frescor declarada e da saída do `convert` sem o extra `analysis`.

### Alterado

- O grupo e a pasta do bruto do anual de todos os satélites passam de `focos-anual` a `focos-historico`, o nome do dataset do lake que ele alimenta (`sync anual` continua valendo). Os arquivos ficam em `focos-historico/focos-historico_<AAAA>@<AAAAMMDD>.zip`.
- O catálogo declara as partes do dataset `focos` (`PARTES`: as pastas `focos-mensal` e `focos-diario`).

### Adicionado

- Teste que percorre o catálogo inteiro e confere que o grupo, a pasta do bruto e o prefixo do arquivo coincidem, que os ids seguem a gramática e que as pastas ligam-se aos datasets do lake.

## [0.1.0] - 2026-12-09

### Adicionado

- Versão inicial do pacote `inpe-fetcher` (`quantilica inpe`).
- Catálogo lido da listagem de diretório (autoindex) do servidor de dados do INPE, em UTF-8 ou ISO-8859-1: o mensal, o diário e o anual de todos os satélites do Brasil, mais o anual do satélite de referência e as pastas da América do Sul, que aparecem no `list` sem baixar. O `sync` baixa o mensal, o diário e o anual de todos os satélites.
- Detector de regeração: depois do download, o conteúdo normalizado (sem BOM, sem diferença de quebra de linha, dentro do ZIP) é comparado com o da versão anterior; arquivo regravado sem mudança de dado é descartado e o lake o pula (`skipped`).
- `check` não faz requisição para arquivo conferido há pouco (12 horas o mensal e o anual, 1 hora o diário) e não rebaixa mês, ano ou dia fechado com o mesmo tamanho antes de 30 dias.
- Cliente HTTP do SDK com uma requisição por segundo ao servidor, no máximo duas transferências simultâneas e pausa do host inteiro depois de um 429 (inclusive com corpo HTML).
- Conversor para o Lake Hive com dois datasets e `inventory()`: `focos` (partições `ano` e `mes`; o mensal e, no mês aberto, os diários que o mensal ainda não cobre, sem repetir foco pelo `id`) e `focos-historico` (partição `ano`; os anuais de 1998 a 2022). O conversor não descarta nem altera colunas e acusa cabeçalho novo na fonte.
- Documentação dos dados em `docs/`: página da fonte e uma página por dataset, com dicionário de variáveis, eras, cuidados de uso e exemplos.
