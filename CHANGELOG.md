# Changelog

Todas as alterações notáveis neste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Alterado

- **O que era cópia local passa a vir do `quantilica-core` e do `quantilica-analytics` (kit do fetcher).** `cli.py` usa `load_host_app`/`standalone_main`; o `convert` do plugin vem de `lazy_lake_convert`; `contrato()` e a mensagem de erro em uma linha usam `load_packaged_contract` e `one_line` do `quantilica-analytics`. Os testes de molde (identidade, CLI autônoma, `convert` sem o extra e documentação) viram uma classe de `quantilica.core.testing`; o que é próprio da fonte continua nos testes daqui. Nada muda na saída dos comandos; a CLI autônoma deixa de alterar `sys.argv` (no Windows, com `quantilica-core` até a 0.44.0, ela também deixa de expandir `~`, variáveis de ambiente e curingas nos argumentos). Os pisos sobem para `quantilica-core>=0.40.0` e `quantilica-analytics>=0.25.0`.

## [0.3.0] - 2026-12-28

### Adicionado

- **Contrato de colunas por dataset** (`src/inpe_fetcher/contratos/focos.columns.toml` e `focos-historico.columns.toml`, empacotados com o fetcher e lidos por `inpe_fetcher.lake.contrato()`): nomes descritivos, nome na fonte, tipo, descrição e unidade de cada coluna. A tabela Variáveis das páginas em `docs/datasets/` passa a derivar deles.

### Alterado

- **BREAKING (para quem lê o lake): os nomes das colunas mudam** (`contract_version` 3, `quantilica.schema_version` 2). `focos`: `id` → `identificador_foco`, `lat` → `latitude`, `lon` → `longitude`, `data_hora_gmt` → `data_hora_passagem`, `satelite` → `nome_satelite`, `municipio` → `nome_municipio`, `estado` → `nome_uf`, `pais` → `nome_pais`, `municipio_id` → `codigo_municipio_ibge`, `estado_id` → `codigo_uf`, `pais_id` → `codigo_pais`, `bioma` → `nome_bioma`, `frp` → `potencia_radiativa_fogo`. `focos-historico`: `data_pas` → `data_hora_passagem`, `satelite` → `nome_satelite`, `pais` → `nome_pais`, `estado` → `nome_uf`, `municipio` → `nome_municipio`, `bioma` → `nome_bioma`, `id_area_industrial` → `codigo_area_industrial`, `frp` → `potencia_radiativa_fogo`. Os valores não mudam; `numero_dias_sem_chuva`, `precipitacao`, `risco_fogo` e `latitude`/`longitude` do histórico mantêm o nome. O instante da passagem passa de `timestamp` sem fuso para `timestamp` com fuso UTC (o mesmo instante). Um lake gerado por versões anteriores precisa ser reconstruído (`convert --force` não basta: misturaria colunas antigas e novas).
- O `-999` de `numero_dias_sem_chuva` e `risco_fogo` continua `-999` (sem sentinela no contrato): as páginas do INPE conferidas não explicam o valor.
- Um valor que não casa com o tipo continua virando nulo, com aviso, mas só até 0,1% dos valores da coluna; acima disso a conversão do arquivo (ou do mês) falha, com a coluna e exemplos na mensagem completa do motor.
- O `focos` tipa cada arquivo do mês com o contrato antes de gravar o grupo, e um mês que já está em dia é pulado sem ler os CSV.
- Uma coluna do CSV que o contrato não declara faz a conversão falhar, com o nome da coluna na mensagem.
- `inpe_fetcher.constants.TIPOS` e `inpe_fetcher.lake.CONTRATO` saem: os tipos e a versão vêm do contrato.
- O extra `analysis` passa a depender de um `quantilica-analytics` (e de um `quantilica-core`) com contrato de colunas tipado (`DataContract.from_toml`, `SCHEMA_VERSION`): os pisos são `quantilica-analytics>=0.22.1` (era 0.18.1) e `quantilica-core>=0.36.0` (era 0.30.0).
- O índice próprio do pacote passa a vir antes do PyPI na resolução do `uv`: o que o índice hospeda vem só dele (um homônimo registrado no PyPI não é escolhido) e o que ele não hospeda cai no PyPI.
- Publicação: a tag precisa ser a versão do `pyproject.toml` e a suíte (matriz completa, `pyright` bloqueante) tem de passar antes de compilar e publicar.
- CI: o push e o PR rodam Python 3.12 e 3.14 (a matriz completa, com o 3.13, fica na tag e no agendamento) e o `pyright` passa a reprovar; o `ruff` ganha teto de complexidade (o código que já passava do limite fica listado e a lista só diminui); os hooks de `pre-commit` e `pre-push` usam o `ruff` já instalado, sem `uv run`.
- README atualizado com o contrato de colunas e os nomes novos.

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
