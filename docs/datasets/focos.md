---
dataset:
  id: focos
  fonte: inpe
  titulo: "Focos de queimadas, 2023 em diante"
  resumo: "Um registro por foco de calor detectado por satélite no Brasil, de janeiro de 2023 em diante, com identificador único, município, bioma e potência radiativa."
  orgao: "Instituto Nacional de Pesquisas Espaciais (INPE), Programa Queimadas"
  pagina_oficial: https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/
  licenca: "A página de dados abertos do Programa Queimadas não declara licença nem termos de uso; os dados são públicos pela Lei 12.527/2011 (LAI) e o Decreto 8.777/2016 (conferido em 2026-12-09)"
  periodicidade: "diária: o arquivo do mês em curso é regravado de madrugada e o do dia várias vezes por dia; o mês fechado só muda quando o INPE o regera"
  cobertura: {inicio: "2023-01", fim: em-curso}
  unidade: "um foco de calor: uma detecção de um satélite, num ponto, num instante"
  granularidade: {espacial: "ponto (latitude e longitude), com município e bioma", temporal: "instante da passagem do satélite (UTC, segundos)"}
  formato_bruto: "CSV UTF-8 sem BOM, separador vírgula, sem aspas, linhas terminadas em LF; o mensal de 2023 vem em ZIP com um CSV e o de 2024 em diante em CSV; o diário é um CSV por dia"
  lake: {estado: convertido, particoes: [ano, mes], chave: [id], colunas: 17}
  unidades_de_medida: {lat: "graus", lon: "graus", numero_dias_sem_chuva: "dias", precipitacao: "mm", risco_fogo: "índice de 0 a 1", frp: "MW"}
  dados_pessoais: nenhum
  eras:
    - {desde: "2023-01", mudanca: "o esquema de 16 colunas, com id (UUID), municipio_id e frp, existe só daqui em diante; antes só há o anual de 13 colunas, sem id (focos-historico)"}
    - {desde: "2024-01", mudanca: "o arquivo mensal deixa de ser ZIP e passa a ser CSV, com o mesmo esquema"}
  revisado_em: 2026-12-11
  versao_fetcher: 0.1.0
---

# Focos de queimadas, 2023 em diante

## Resumo

Cada linha é um foco de calor que um satélite detectou no Brasil: onde (latitude, longitude, município, estado e bioma), quando (UTC), por qual satélite e com que potência radiativa. Vale de janeiro de 2023 em diante e tem `id`. Os anos de 1998 a 2022 estão em `focos-historico`, que não tem `id`.

## Ficha técnica

<!-- gerado:ficha -->

| Campo | Valor |
|---|---|
| Dataset | `inpe/focos` |
| Órgão | Instituto Nacional de Pesquisas Espaciais (INPE), Programa Queimadas |
| Página oficial | https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/ |
| Licença | A página de dados abertos do Programa Queimadas não declara licença nem termos de uso; os dados são públicos pela Lei 12.527/2011 (LAI) e o Decreto 8.777/2016 (conferido em 2026-12-09) |
| Periodicidade | diária: o arquivo do mês em curso é regravado de madrugada e o do dia várias vezes por dia; o mês fechado só muda quando o INPE o regera |
| Cobertura | 2023-01 a em-curso |
| Unidade (uma linha) | um foco de calor: uma detecção de um satélite, num ponto, num instante |
| Granularidade | espacial: ponto (latitude e longitude), com município e bioma; temporal: instante da passagem do satélite (UTC, segundos) |
| Formato bruto | CSV UTF-8 sem BOM, separador vírgula, sem aspas, linhas terminadas em LF; o mensal de 2023 vem em ZIP com um CSV e o de 2024 em diante em CSV; o diário é um CSV por dia |
| Estado no lake | convertido |
| Partições | `ano`, `mes` |
| Chave | `id` |
| Colunas | 17 |
| Unidades de medida | `lat`: graus; `lon`: graus; `numero_dias_sem_chuva`: dias; `precipitacao`: mm; `risco_fogo`: índice de 0 a 1; `frp`: MW |
| Dados pessoais | nenhum |
| Eras | 2023-01: o esquema de 16 colunas, com id (UUID), municipio_id e frp, existe só daqui em diante; antes só há o anual de 13 colunas, sem id (focos-historico); 2024-01: o arquivo mensal deixa de ser ZIP e passa a ser CSV, com o mesmo esquema |
| Revisado em | 2026-12-11 |
| Versão do fetcher | 0.1.0 |

## Origem e coleta

- **Origem:** `https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/Brasil/focos_mensal_br_<AAAAMM>.<zip|csv>` e `.../diario/Brasil/focos_diario_br_<AAAAMMDD>.csv`.
- **No bruto:** `focos-mensal/focos-mensal_<AAAA-MM>@<AAAAMMDD>.<ext>` e `focos-diario/focos-diario_<AAAA-MM-DD>@<AAAAMMDD>.csv`; o carimbo `@AAAAMMDD` é o `Last-Modified` da fonte.
- **O que cada pasta traz.** O mensal é regravado todo dia de madrugada com os dias até a véspera e, depois do mês, fica como está (o fechamento sai no primeiro dia do mês seguinte). O diário guarda cerca de 30 dias; o arquivo do dia em curso é regravado várias vezes.
- **Regravação de mês fechado.** O INPE regera meses fechados de tempos em tempos (o mensal de 2024 inteiro em 2026-06-03). Depois de baixar, o fetcher compara o conteúdo normalizado (sem BOM, sem diferença de quebra de linha, dentro do ZIP) com o da versão anterior: se o dado é o mesmo, descarta o arquivo novo e mantém a anterior; se mudou, guarda as duas lado a lado.
- **Frescor.** O mês em curso é conferido a cada 12 horas; o diário, a cada hora. Mês fechado (e diário com mais de um dia) com o mesmo tamanho na fonte só é conferido de novo depois de 30 dias.
- **Ritmo.** Uma requisição por segundo ao servidor e duas transferências ao mesmo tempo, com pausa do host inteiro depois de um 429.

## Conteúdo

- Um foco por linha. Em 2026-12 (dias 1 a 9): 90.568 linhas com 90.568 `id` distintos, 27 estados, 6 biomas, 10 satélites. Em 2023-01: 40.979 linhas e 14 satélites.
- Cobertura: de 2023-01 em diante, em meses fechados mais o mês aberto.
- **Mensal e diário no mesmo Parquet.** O lake guarda um Parquet por mês com o arquivo mensal e os diários dos dias que o mensal ainda não traz. O mensal regravado de madrugada cobre os dias até a véspera da gravação (o carimbo do nome é a data da gravação), então o diário de um dia anterior ao carimbo sai do Parquet, e o do dia em curso entra. Em 2026-12-09 o mensal (carimbo 20261209) tinha 89.847 focos de 1 a 8 de dezembro; o diário do dia 8 tinha 7.499, todos já no mensal, e o do dia 9 tinha 721, nenhum no mensal. Um foco que aparece nos dois entra uma vez só: o diário perde as linhas cujo `id` já está no mensal.
- **Eras.** Ver o cabeçalho: o esquema com `id` existe só a partir de 2023-01, e o mensal vira CSV em 2024-01.

## Variáveis

Latitude, longitude, as quatro medidas numéricas e o instante da passagem do satélite têm tipo no lake; `id`, códigos, nomes e `_origem` continuam texto. O campo vazio vira nulo e o `-999` da fonte continua `-999`. A coluna "Na fonte" mostra o cabeçalho do CSV.

| Coluna no lake | Na fonte | Tipo | Descrição | Unidade / códigos | Período |
|---|---|---|---|---|---|
| `id` | `id` | texto | Identificador do foco (UUID); é a chave | UUID | todo |
| `lat` | `lat` | decimal (Float64) | Latitude do foco; a fonte a publica com espaços à esquerda, que saem na conversão | graus decimais (6 casas ou menos), sul negativo | todo |
| `lon` | `lon` | decimal (Float64) | Longitude do foco; a fonte a publica com espaços à esquerda, que saem na conversão | graus decimais, oeste negativo | todo |
| `data_hora_gmt` | `data_hora_gmt` | instante (Timestamp, microssegundos) | Data e hora da passagem do satélite, em UTC; o tipo não carrega fuso | UTC, resolução de segundos | todo |
| `satelite` | `satelite` | texto | Satélite (ou sensor) que detectou o foco | texto (`AQUA_M-T`, `NOAA-20`, `NOAA-21`, `GOES-16`, `GOES-19`, `METOP-B`, `MSG-03`, `NPP-375`...) | todo |
| `municipio` | `municipio` | texto | Nome do município do foco, em maiúsculas | texto | todo |
| `estado` | `estado` | texto | Nome da UF, em maiúsculas | texto (`PARÁ`, `MATO GROSSO`...) | todo |
| `pais` | `pais` | texto | País | `Brasil` | todo |
| `municipio_id` | `municipio_id` | texto | Código IBGE do município | 7 dígitos | todo |
| `estado_id` | `estado_id` | texto | Código IBGE da UF | 2 dígitos | todo |
| `pais_id` | `pais_id` | texto | Código do país | `33` (Brasil) | todo |
| `numero_dias_sem_chuva` | `numero_dias_sem_chuva` | decimal (Float64) | Dias seguidos sem chuva até o foco, segundo o produto de risco de fogo do Programa Queimadas; só traz valores inteiros, mas fica decimal como as outras medidas | dias; `-999` quando não há valor (a fonte o escreve assim, e o lake o mantém) | todo |
| `precipitacao` | `precipitacao` | decimal (Float64) | Precipitação associada ao foco, no produto de risco de fogo | mm | todo |
| `risco_fogo` | `risco_fogo` | decimal (Float64) | Índice de risco de fogo do ponto | 0 a 1; `-999` quando não há valor (a fonte o escreve assim, e o lake o mantém) | todo |
| `bioma` | `bioma` | texto | Bioma do ponto | `Amazônia`, `Cerrado`, `Caatinga`, `Mata Atlântica`, `Pampa`, `Pantanal` | todo |
| `frp` | `frp` | decimal (Float64) | Potência radiativa do fogo (FRP) | MW; nulo quando o sensor não a mede | todo |
| `_origem` | — (conversor) | texto | Arquivo bruto de origem da linha (`focos-mensal_2026-12` ou `focos-diario_2026-12-09`); o rodapé do Parquet lista os arquivos do mês, com sha256 e número de linhas | chave do arquivo bruto | todo |
| `ano` | nome do arquivo | inteiro | Ano do arquivo; é a partição | AAAA | todo |
| `mes` | nome do arquivo | inteiro | Mês do arquivo; é a partição | 1 a 12 | todo |

## No lake

- Dataset `inpe/focos`, particionado por `ano` e `mes`; um Parquet por mês (`focos_<AAAAMM>.parquet`), que reúne o arquivo mensal e os diários do mês que ele ainda não cobre. A coluna `_origem` traz o arquivo de cada linha, e o rodapé do Parquet (`quantilica.members`) lista cada arquivo com sha256 e linhas.
- Nenhuma coluna é descartada nem renomeada. O conversor lê o CSV todo como texto (o que preserva `id` e códigos) e depois tipa `lat`, `lon`, `numero_dias_sem_chuva`, `precipitacao`, `risco_fogo` e `frp` como `Float64` e `data_hora_gmt` como `Timestamp` (UTC, microssegundos, sem fuso no tipo); a conversão tira os espaços das pontas de latitude e longitude. `id`, `satelite`, `municipio`, `estado`, `pais`, `municipio_id`, `estado_id`, `pais_id` e `bioma` ficam texto (`municipio_id` é código, não número). O campo vazio vira nulo.
- **O `-999` fica `-999`.** É a convenção da fonte para "sem valor" em `numero_dias_sem_chuva` e `risco_fogo`, e o lake espelha a fonte: trocá-lo por nulo é decisão de quem analisa.
- **Valor fora do formato.** Um valor que não casa com o tipo (texto onde se espera número, instante inválido) vira nulo, a linha fica, e a conversão avisa quantos valores, por coluna e por arquivo. Nos arquivos conferidos (2023-01, 2026-12-10) nenhum valor ficou de fora.
- Fora as colunas do bruto entram `_origem` e as partições `ano` e `mes`.
- Os Parquets gravados antes dos tipos (tudo texto) são regravados na próxima conversão, no mesmo arquivo.
- O mês aberto é reescrito a cada conversão em que algum arquivo mudou; o mês fechado é pulado pelo sha256 do bruto. Um arquivo regravado sem mudança de dado não chega ao lake (o fetcher o descarta antes).
- Cabeçalho novo na fonte (coluna a mais ou a menos) é erro explícito da conversão daquele mês, e não coluna perdida ou colunas diferentes entre arquivos do mesmo Parquet; uma era nova pede dataset próprio.
- A partição `ano`/`mes` é a do arquivo bruto. Conferido em 2023-01 e 2026-12: `data_hora_gmt` fica dentro do mês do arquivo (de 2023-01-01 01:13:30 a 2023-01-31 23:56:05).

## Cuidados de uso

- **`-999` não é medida.** `numero_dias_sem_chuva` e `risco_fogo` usam `-999` para "sem valor" (4.283 e 459 linhas em 2026-12; 1.628 e 680 em 2023-01), e o lake o mantém como número. Troque por nulo antes de somar ou tirar média (`pl.col("risco_fogo").replace(-999, None)`); sem isso o `-999` entra na média.
- **Campos vazios.** Em 2026-12, 8.220 linhas (9%) não têm dias sem chuva, precipitação nem risco de fogo e 7.871 não têm `frp`; o vazio depende do satélite e do produto de risco de fogo.
- **O mês aberto muda.** O arquivo do mês em curso é regravado todo dia e o do dia várias vezes: os números de dezembro de 2026 em 2026-12-09 não são os finais. O diário do dia em curso tem só as primeiras horas (721 focos até 07:40 UTC).
- **Cada linha é a detecção de um satélite.** Contar linhas soma as detecções de todos os satélites, e o número de satélites ativos muda de um ano para outro (2023-01 tem 14, 2026-12 tem 10). Para comparar anos, use um satélite só: o INPE usa o `AQUA_M-T` como satélite de referência (pasta `anual/Brasil_sat_ref`).
- **Município pelo código, não pelo nome.** 2.145 nomes distintos para 2.199 códigos em 2026-12: há nomes repetidos em UFs diferentes. Use `municipio_id`.
- **Antes de 2023.** Para os anos até 2022, use `focos-historico`, que tem 13 colunas e não tem `id` nem `municipio_id`. As duas séries se emendam em 2022/2023, mas não são o mesmo esquema.
- Conferido em 2026-12-09 com o fetcher 0.1.0, em 2023-01 (40.979 linhas = bruto) e 2026-12 (89.847 do mensal + 721 do diário do dia 9 = 90.568 linhas, 90.568 `id` distintos).
- Tipos conferidos em 2026-12-11, em 2023-01 (40.979 linhas = bruto; 1.628 `-999` em `numero_dias_sem_chuva` e 680 em `risco_fogo` mantidos; 4.407 nulos nas três colunas de risco de fogo e 356 em `frp`, os mesmos do bruto) e no diário de 2026-12-10 (9.127 linhas; 306 e 44 `-999`; 823 nulos em `frp`). Nenhum valor fora do formato.

## Exemplos

```python
import polars as pl

focos = pl.scan_parquet("lake/inpe/focos/**/*.parquet", hive_partitioning=True)
por_bioma = (
    focos.filter(pl.col("satelite") == "AQUA_M-T")  # satélite de referência
    .filter(pl.col("risco_fogo") != -999)  # -999: sem valor
    .group_by("ano", "bioma")
    .agg(pl.len().alias("focos"), pl.col("risco_fogo").mean().alias("risco_medio"))
    .sort("ano", "bioma")
    .collect()
)
```

## Referências

- Programa Queimadas, dados abertos: https://terrabrasilis.dpi.inpe.br/queimadas/portal/dados-abertos/
- Servidor de transferência (focos em CSV): https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/
