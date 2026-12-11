---
dataset:
  id: focos-historico
  fonte: inpe
  titulo: "Focos de queimadas, 1998 a 2022, todos os satélites"
  resumo: "Um registro por foco de calor detectado por satélite no Brasil de 1998 a 2022, de todos os satélites, sem identificador do foco."
  orgao: "Instituto Nacional de Pesquisas Espaciais (INPE), Programa Queimadas"
  pagina_oficial: https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/
  licenca: "A página de dados abertos do Programa Queimadas não declara licença nem termos de uso; os dados são públicos pela Lei 12.527/2011 (LAI) e o Decreto 8.777/2016 (conferido em 2026-12-09)"
  periodicidade: "anual: um arquivo por ano, regerado pelo INPE de tempos em tempos (os de 1998 a 2002 em 2026-06-17, os de 2003 a 2017 em 2025-09-08); sem atualização corrente, porque o período está fechado"
  cobertura: {inicio: "1998", fim: "2022"}
  unidade: "um foco de calor: uma detecção de um satélite, num ponto, num instante"
  granularidade: {espacial: "ponto (latitude e longitude), com município e bioma", temporal: "instante da passagem do satélite (UTC, segundos)"}
  formato_bruto: "ZIP com um CSV (o nome do membro varia: com ou sem a pasta tmp/), UTF-8 sem BOM, separador vírgula, sem aspas, linhas terminadas em LF"
  lake: {estado: convertido, particoes: [ano], chave: [], colunas: 13}
  unidades_de_medida: {latitude: "graus", longitude: "graus", numero_dias_sem_chuva: "dias", precipitacao: "mm", risco_fogo: "índice de 0 a 1", frp: "MW"}
  dados_pessoais: nenhum
  eras:
    - {desde: "1998-01", mudanca: "numero_dias_sem_chuva, precipitacao, risco_fogo e frp vêm vazios; só os satélites NOAA-12 e ATSR em 1998"}
    - {desde: "2014-01", mudanca: "numero_dias_sem_chuva, precipitacao e risco_fogo passam a vir preenchidos (vazios em 1998 a 2013); frp só aparece a partir de 2018 (algumas linhas em 2013 e 2017)"}
    - {desde: "2018-01", mudanca: "frp preenchido em mais da metade das linhas; até 2022 os campos de latitude, longitude, dias sem chuva e id_area_industrial vêm preenchidos com espaços (` 14 `, ` 0 `)"}
  revisado_em: 2026-12-11
  versao_fetcher: 0.2.0
---

# Focos de queimadas, 1998 a 2022, todos os satélites

## Resumo

Série histórica dos focos de calor no Brasil de 1998 a 2022, de todos os satélites que o Programa Queimadas usou, um arquivo por ano. Não tem `id` do foco nem `municipio_id`. De 2023 em diante, use `focos`, que tem `id`. O anual de 2023 em diante existe na fonte e fica só no bruto.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `inpe/focos-historico` |
| Órgão | Instituto Nacional de Pesquisas Espaciais (INPE), Programa Queimadas |
| Página oficial | https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/ |
| Licença | A página de dados abertos do Programa Queimadas não declara licença nem termos de uso; os dados são públicos pela Lei 12.527/2011 (LAI) e o Decreto 8.777/2016 (conferido em 2026-12-09) |
| Periodicidade | anual: um arquivo por ano, regerado pelo INPE de tempos em tempos (os de 1998 a 2002 em 2026-06-17, os de 2003 a 2017 em 2025-09-08); sem atualização corrente, porque o período está fechado |
| Cobertura | 1998 a 2022 |
| Unidade (uma linha) | um foco de calor: uma detecção de um satélite, num ponto, num instante |
| Granularidade | espacial: ponto (latitude e longitude), com município e bioma; temporal: instante da passagem do satélite (UTC, segundos) |
| Formato bruto | ZIP com um CSV (o nome do membro varia: com ou sem a pasta tmp/), UTF-8 sem BOM, separador vírgula, sem aspas, linhas terminadas em LF |
| Estado no lake | convertido |
| Partições | `ano` |
| Chave | — |
| Colunas | 13 |
| Unidades de medida | `latitude`: graus; `longitude`: graus; `numero_dias_sem_chuva`: dias; `precipitacao`: mm; `risco_fogo`: índice de 0 a 1; `frp`: MW |
| Dados pessoais | nenhum |
| Eras | 1998-01: numero_dias_sem_chuva, precipitacao, risco_fogo e frp vêm vazios; só os satélites NOAA-12 e ATSR em 1998; 2014-01: numero_dias_sem_chuva, precipitacao e risco_fogo passam a vir preenchidos (vazios em 1998 a 2013); frp só aparece a partir de 2018 (algumas linhas em 2013 e 2017); 2018-01: frp preenchido em mais da metade das linhas; até 2022 os campos de latitude, longitude, dias sem chuva e id_area_industrial vêm preenchidos com espaços (` 14 `, ` 0 `) |
| Revisado em | 2026-12-11 |
| Versão do fetcher | 0.2.0 |

## Origem e coleta

- **Origem:** `https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/anual/Brasil_todos_sats/focos_br_todos-sats_<AAAA>.zip`, de 1998 a 2025.
- **No bruto:** `focos-historico/focos-historico_<AAAA>@<AAAAMMDD>.zip`; o carimbo `@AAAAMMDD` é o `Last-Modified` da fonte.
- **Regravação.** O INPE regera os anuais de anos fechados (1998 a 2002 em 2026-06-17; 2003 a 2017 em 2025-09-08; 2018 a 2022 em 2023-10-10), com outro `Last-Modified`, outro ETag e, às vezes, outro nome de membro no ZIP (`tmp/focos_br_todos-sats_2000.csv` em 2000 e 2025, `focos_br_todos-sats_2018.csv` em 2018). Depois de baixar, o fetcher compara o conteúdo normalizado com o da versão anterior: se o dado é o mesmo, descarta o arquivo novo e o lake não reconverte; se mudou, guarda as duas versões lado a lado.
- **Frescor.** Ano fechado com o mesmo tamanho na fonte só é conferido de novo depois de 30 dias.
- **Anos de 2023 em diante.** O fetcher também baixa o anual de 2023 a 2025 (62 a 112 MB), mas o lake os pula: o mensal os substitui, e tem `id`.

## Conteúdo

- Um foco por linha, sem chave. 2000: 123.453 linhas (satélites `NOAA-12`, `TERRA_M-T`, `ATSR`, `TERRA_M-M`), de 2000-01-01 21:00:00 a 2000-12-31 15:25:00.
- Cobertura do lake: 1998 a 2022. O anual de 2023 (68 MB) e os seguintes existem na fonte, e o mensal os cobre com `id`.
- **Eras de preenchimento** (conferidas em 2026-12-09 nas primeiras 70 a 80 mil linhas de cada ano, de 1998, 2013, 2014, 2016, 2017, 2018, 2019 e 2022, e nas primeiras linhas de 2000, 2001, 2005, 2010, 2012, 2015 e 2021):
  - 1998 a 2013: `numero_dias_sem_chuva`, `precipitacao` e `risco_fogo` vazios;
  - 2014 a 2017: os três campos preenchidos, sem espaços; `frp` praticamente vazio;
  - 2018 a 2022: os três campos preenchidos e `frp` em 52% das linhas em 2018 e 68% em 2022 (47.133 de 69.445); latitude, longitude, `numero_dias_sem_chuva` e `id_area_industrial` vêm com espaços dos dois lados (` 14 `, `  -11.415200 `).

## Variáveis

Latitude, longitude, as quatro medidas numéricas e o instante da passagem do satélite têm tipo no lake; `id_area_industrial`, códigos e nomes continuam texto. O campo vazio vira nulo e o `-999` da fonte continua `-999`. A coluna "Na fonte" mostra o cabeçalho do CSV.

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `latitude` | `latitude` | decimal (Float64) | Latitude do foco; a fonte a publica com espaços à esquerda (e à direita em 2018 a 2022), que saem na conversão | graus decimais, sul negativo | todo |
| `longitude` | `longitude` | decimal (Float64) | Longitude do foco; a fonte a publica com espaços à esquerda (e à direita em 2018 a 2022), que saem na conversão | graus decimais, oeste negativo | todo |
| `data_pas` | `data_pas` | instante (Timestamp, microssegundos) | Data e hora da passagem do satélite, em UTC; o tipo não carrega fuso | UTC, resolução de segundos | todo |
| `satelite` | `satelite` | texto | Satélite (ou sensor) que detectou o foco | texto (`NOAA-12`, `ATSR`, `AQUA_M-T`, `TERRA_M-T`, `GOES-12`, `MSG-02`, `NPP-375`, `METOP-B`, `GOES-16`...) | todo |
| `pais` | `pais` | texto | País | `Brasil` | todo |
| `estado` | `estado` | texto | Nome da UF, em maiúsculas | texto | todo |
| `municipio` | `municipio` | texto | Nome do município do foco, em maiúsculas | texto | todo |
| `bioma` | `bioma` | texto | Bioma do ponto | `Amazônia`, `Cerrado`, `Caatinga`, `Mata Atlântica`, `Pampa`, `Pantanal`; vazio em 16 linhas de 2000 | todo |
| `numero_dias_sem_chuva` | `numero_dias_sem_chuva` | decimal (Float64) | Dias seguidos sem chuva até o foco, segundo o produto de risco de fogo do Programa Queimadas; só traz valores inteiros, mas fica decimal como as outras medidas | dias; `-999` quando não há valor (a fonte o escreve assim, e o lake o mantém); nulo de 1998 a 2013 | 2014 a 2022 |
| `precipitacao` | `precipitacao` | decimal (Float64) | Precipitação associada ao foco, no produto de risco de fogo | mm; nulo de 1998 a 2013 | 2014 a 2022 |
| `risco_fogo` | `risco_fogo` | decimal (Float64) | Índice de risco de fogo do ponto | 0 a 1; `-999` quando não há valor (a fonte o escreve assim, e o lake o mantém); nulo de 1998 a 2013 | 2014 a 2022 |
| `id_area_industrial` | `id_area_industrial` | texto | Identificador da área industrial em que o foco caiu; `0` quando não é o caso. É código: fica texto, com os espaços da fonte em 2018 a 2022 (` 0 `) | código inteiro (`0` em 123.453 linhas de 2000; `220` em 2020) | todo |
| `frp` | `frp` | decimal (Float64) | Potência radiativa do fogo (FRP) | MW; nulo quando o sensor não a mede | 2013 a 2022 (esparso até 2017) |
| `ano` | nome do arquivo | inteiro | Ano do arquivo; é a partição | AAAA | todo |

## No lake

- Dataset `inpe/focos-historico`, particionado por `ano`; um Parquet por ano (`focos-historico_<AAAA>.parquet`).
- Nenhuma coluna é descartada nem renomeada. O conversor lê o CSV todo como texto e depois tipa `latitude`, `longitude`, `numero_dias_sem_chuva`, `precipitacao`, `risco_fogo` e `frp` como `Float64` e `data_pas` como `Timestamp` (UTC, microssegundos, sem fuso no tipo); a conversão tira os espaços das pontas desses campos. `satelite`, `pais`, `estado`, `municipio`, `bioma` e `id_area_industrial` ficam texto, e `id_area_industrial` mantém os espaços de 2018 a 2022. O campo vazio vira nulo.
- **O `-999` fica `-999`.** É a convenção da fonte para "sem valor" em `numero_dias_sem_chuva` e `risco_fogo`, e o lake espelha a fonte: trocá-lo por nulo é decisão de quem analisa.
- **Valor fora do formato.** Um valor que não casa com o tipo vira nulo, a linha fica, e a conversão avisa quantos valores, por coluna e por ano (o Parquet também guarda a contagem em `quantilica.cast_nulls`). Nos anuais conferidos (1998, 2014, 2018 e 2022) nenhum valor ficou de fora.
- Os Parquets gravados antes dos tipos (tudo texto) são regravados na próxima conversão, no mesmo arquivo.
- O conversor lê o único CSV do ZIP, seja qual for o nome do membro, e confere o cabeçalho de 13 colunas; coluna a mais ou a menos é erro explícito da conversão daquele ano, e não coluna perdida.
- A partição `ano` é a do nome do arquivo, e não a do campo `data_pas` (as duas coincidem em 2000).
- Só os anos de 1998 a 2022 vão para o lake; o anual de 2023 em diante é do bruto.

## Cuidados de uso

- **`-999` não é medida.** Vale para `numero_dias_sem_chuva` e `risco_fogo`, como em `focos`, e o lake o mantém como número: troque por nulo antes de somar ou tirar média.
- **`id_area_industrial` é texto com espaços** em 2018 a 2022 (` 0 `, ` 220 `). Faça `strip` antes de comparar ou de converter para número.
- **Vazios por era.** Os campos de chuva e risco de fogo só existem de 2014 em diante; `frp` só tem valor de verdade a partir de 2018. Não compare médias entre eras.
- **A série de todos os satélites não é comparável entre anos.** O número de satélites e os sensores mudam (1998 só tem `NOAA-12` e `ATSR`; 2022 tem `AQUA_M-T`, `GOES-16`, `METOP-B`, `METOP-C`, `MSG-03`, `NPP-375` e outros). O INPE usa o satélite de referência `AQUA_M-T` para a série comparável, na pasta `anual/Brasil_sat_ref`, que este pacote lista mas ainda não baixa.
- **Sem `id`.** Não há chave: duas linhas iguais são duas detecções iguais. Para cruzar com `focos` a partir de 2023, use latitude, longitude, `data_pas` e `satelite`, ou use `focos`.
- **Emenda com `focos`.** O anual de 2023 em diante descreve os mesmos focos que o mensal, com outro esquema (sem `id`). O lake usa o mensal, então `focos-historico` termina em 2022 e `focos` começa em 2023: não há sobreposição, e não se deve juntar o anual de 2023 do bruto com `focos`.
- Conferido em 2026-12-09 com o fetcher 0.1.0, no anual de 2000 (123.453 linhas = bruto).
- Tipos conferidos em 2026-12-11 nos anuais de 1998 (139.222 linhas), 2014 (1.855.400), 2018 (1.826.081) e 2022 (4.590.402), todos com as linhas do bruto: os nulos de cada coluna tipada são os mesmos do bruto (vazios), o `-999` de `numero_dias_sem_chuva` e `risco_fogo` foi mantido (2022: 68.909 e 51.091) e nenhum valor ficou fora do formato.

## Exemplos

```python
import polars as pl

hist = pl.scan_parquet("lake/inpe/focos-historico/**/*.parquet", hive_partitioning=True)
por_ano = (
    hist.filter(pl.col("satelite") == "AQUA_M-T")  # satélite de referência
    .group_by("ano")
    .agg(pl.len().alias("focos"))
    .sort("ano")
    .collect()
)
```

## Referências

- Programa Queimadas, dados abertos: https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/
- Servidor de transferência (focos anuais em CSV): https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/anual/Brasil_todos_sats/
