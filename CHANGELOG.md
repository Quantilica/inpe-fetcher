# Changelog

Todas as alterações notáveis neste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.2.2] - 2026-12-13

### Corrigido

- `convert` sem o extra `analysis` sai com código 1 e a instrução de instalação, sem traceback: a falta do extra volta a ser `ImportError`, que o `convert` do SDK trata.

## [0.2.1] - 2026-12-11

### Alterado

- Pisos das dependências corrigidos para as menores versões com as quais a suíte passa (`duckdb>=1.4.2`). O CI passa a testar também o piso (`lowest-direct`).

## [0.2.0] - 2026-12-11

### Alterado

- Os Parquets de `focos` e `focos-historico` passam a ter tipo. Latitude, longitude, `numero_dias_sem_chuva`, `precipitacao`, `risco_fogo` e `frp` são `Float64`, e o instante da passagem do satélite (`data_hora_gmt` em `focos`, `data_pas` em `focos-historico`) é `Timestamp` em UTC, com microssegundos. Antes tudo era texto. Os espaços das pontas que a fonte põe em latitude e longitude saem na conversão do tipo. `id`, códigos (`municipio_id`, `estado_id`, `pais_id`), nomes, satélite e `id_area_industrial` continuam texto. Nenhuma coluna é descartada ou renomeada e nenhuma linha se perde.
- O `-999` que a fonte usa para "sem valor" em `numero_dias_sem_chuva` e `risco_fogo` continua `-999`; o lake não o troca por nulo.
- Valor que não casa com o tipo vira nulo, e a conversão avisa quantos valores, por coluna e por arquivo (`ConvertResult.warnings`); o arquivo não é recusado.
- O contrato do conversor sobe para a versão 2: os Parquets gravados em texto não ficam "em dia" e são regravados, no mesmo arquivo, na próxima conversão. Quem lê o lake deve reconverter o que já tem; consultas que faziam `cast` de texto para número continuam valendo, e as que comparavam texto devem ser revistas.

## [0.1.0] - 2026-12-09

### Adicionado

- Versão inicial do pacote `inpe-fetcher` (`quantilica inpe`).
- Catálogo lido da listagem de diretório (autoindex) do servidor de dados do INPE, em UTF-8 ou ISO-8859-1: o mensal, o diário e o anual de todos os satélites do Brasil, mais o anual do satélite de referência e as pastas da América do Sul, que aparecem no `list` sem baixar. O `sync` baixa o mensal, o diário e o anual de todos os satélites.
- Detector de regeração: depois do download, o conteúdo normalizado (sem BOM, sem diferença de quebra de linha, dentro do ZIP) é comparado com o da versão anterior; arquivo regravado sem mudança de dado é descartado e o lake o pula (`skipped`).
- `check` não faz requisição para arquivo conferido há pouco (12 horas o mensal e o anual, 1 hora o diário) e não rebaixa mês, ano ou dia fechado com o mesmo tamanho antes de 30 dias.
- Cliente HTTP do SDK com uma requisição por segundo ao servidor, no máximo duas transferências simultâneas e pausa do host inteiro depois de um 429 (inclusive com corpo HTML).
- Conversor para o Lake Hive com dois datasets e `inventory()`: `focos` (partições `ano` e `mes`; o mensal e, no mês aberto, os diários que o mensal ainda não cobre, sem repetir foco pelo `id`) e `focos-historico` (partição `ano`; os anuais de 1998 a 2022). O conversor não descarta nem altera colunas e acusa cabeçalho novo na fonte.
- Documentação dos dados em `docs/`: página da fonte e uma página por dataset, com dicionário de variáveis, eras, cuidados de uso e exemplos.
- Testes da política de frescor declarada e da saída do `convert` sem o extra `analysis`.
- Teste que percorre o catálogo inteiro e confere que o grupo, a pasta do bruto e o prefixo do arquivo coincidem, que os ids seguem a gramática e que as pastas ligam-se aos datasets do lake.
