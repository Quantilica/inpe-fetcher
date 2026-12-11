# INPE, Programa Queimadas: focos de calor (`inpe`)

O `inpe-fetcher` coleta os arquivos de focos de queimadas e incêndios que o Programa Queimadas do Instituto Nacional de Pesquisas Espaciais (INPE) publica em CSV e os converte para o lake em Parquet. O foco é a detecção de calor por satélite num ponto do território, com data e hora, município, bioma e (nos arquivos mais novos) potência radiativa. Este pacote cobre o Brasil; o catálogo (`quantilica inpe list`) mostra também as pastas da América do Sul, sem baixá-las.

| Dataset | O que é | Arquivo na fonte | Desde | Página |
|---|---|---|---|---|
| `focos` | Focos de 2023 em diante, com `id` único, município e potência radiativa | `mensal/Brasil/focos_mensal_br_<AAAAMM>` e `diario/Brasil/focos_diario_br_<AAAAMMDD>.csv` | 2023-01 | [focos](datasets/focos.md) |
| `focos-historico` | Focos de 1998 a 2022 de todos os satélites, sem `id` | `anual/Brasil_todos_sats/focos_br_todos-sats_<AAAA>.zip` | 1998 | [focos-historico](datasets/focos-historico.md) |

## Como o INPE publica

- **Servidor.** `https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/`, com listagem de diretório (autoindex do Apache) em UTF-8. Não há catálogo além da própria listagem; o `list` a lê a cada execução, então mostra o que a fonte publica no dia.
- **Pastas.** `mensal/Brasil` (um arquivo por mês desde 2023-01, ZIP até 2023-12 e CSV de 2024 em diante), `diario/Brasil` (um CSV por dia, numa janela de cerca de 30 dias), `anual/Brasil_todos_sats` (um ZIP por ano, 1998 a 2025) e `anual/Brasil_sat_ref` (só o satélite de referência, 2003 a 2025). Há pastas paralelas para a América do Sul, uma pasta de focos por estado (`anual/EstadosBr_sat_ref`) e uma janela de dez minutos (`10min`).
- **Três famílias de esquema** (conferidas em 2026-12-09):
  - mensal e diário do Brasil: 16 colunas, com `id` (UUID), `municipio_id` e `frp`;
  - anual de todos os satélites: 13 colunas, sem `id`;
  - anual do satélite de referência: 9 colunas, com `id_bdq` e `foco_id`.
- **Texto.** CSV em UTF-8 sem BOM, separador vírgula, linhas terminadas em LF, sem aspas (nenhum campo traz vírgula), datas em UTC sem sufixo de fuso (`2026-12-09 07:40:00`). Latitude e longitude vêm com espaços à esquerda, e os anuais de 2018 a 2022 trazem os campos numéricos preenchidos com espaços (` 14 `).
- **Regravação.** A fonte regrava arquivos já publicados: o mensal do mês em curso todo dia, de madrugada; o diário do dia várias vezes; anos fechados de tempos em tempos (o mensal de 2024 inteiro em junho de 2026, os anuais de 1998 a 2002 na mesma época, os de 2003 a 2017 em setembro de 2025). O fetcher compara o conteúdo e só guarda uma versão nova quando o dado mudou.
- **Ritmo.** O fetcher pede no máximo uma requisição por segundo ao servidor e duas transferências ao mesmo tempo; diante de um 429 (mesmo com corpo HTML), pausa o host inteiro.
- **Tamanho.** O mensal vai de 1,4 MB a 389 MB (setembro de 2024) e os anuais de 2 MB a 112 MB (2024).

## O que o pacote baixa

- `quantilica inpe sync`: o mensal e o diário do Brasil e o anual de todos os satélites (`focos-mensal`, `focos-diario` e `focos-historico`).
- Só uma família: `quantilica inpe sync mensal`, `sync diario` ou `sync anual`.
- Fora da primeira versão (aparecem no `list`, sem baixar): o anual do satélite de referência do Brasil e as três pastas da América do Sul (mensal, diário e anual de referência).
- Fora do catálogo: os focos por estado (`anual/EstadosBr_sat_ref`) e a janela de dez minutos (`10min`, volátil).
- O mesmo servidor publica outros produtos do Programa Queimadas (área queimada, eventos, risco de fogo e variáveis meteorológicas); este pacote não os cobre.

## Como o lake junta as pastas

- No bruto, cada pasta leva o nome do dataset que alimenta ou é uma parte dele: `focos-mensal` e `focos-diario` são as duas partes de `focos`, e `focos-historico` é a pasta do dataset de mesmo nome. O nome do arquivo começa pelo nome da pasta.
- `focos` junta o mensal e o diário: um Parquet por mês, com o arquivo mensal e, no mês aberto, os diários dos dias que o mensal ainda não traz. Um foco que está nos dois entra uma vez só.
- `focos-historico` vem do anual de todos os satélites de 1998 a 2022. Em 2023 os dois se sobrepõem, e o mensal vence porque tem `id`; o anual de 2023 em diante fica só no bruto.

## Quebras que valem para o conjunto

- **2023-01:** nasce o esquema de 16 colunas com `id`. Antes disso só existe o anual de 13 colunas.
- **2024-01:** o mensal deixa de ser ZIP e passa a ser CSV, com o mesmo esquema.
- **Espaços nos números:** nos anuais de 2018 a 2022 os campos numéricos vêm preenchidos com espaços; nos demais, não. A conversão para número tira os espaços; `id_area_industrial`, que é código, fica texto como a fonte o publica.
- **Tipos no lake:** latitude, longitude, dias sem chuva, precipitação, risco de fogo e `frp` são `Float64`; o instante da passagem do satélite é `Timestamp` (UTC); `id`, códigos, nomes e satélite são texto. Campo vazio é nulo e nenhuma linha é descartada.
- **Valor ausente:** `-999` em `numero_dias_sem_chuva` e `risco_fogo` quer dizer "sem valor" e aparece nos anuais e nos mensais. O lake mantém o `-999` como a fonte o escreve.
- Dados pessoais: nenhum. Os arquivos descrevem focos de calor em pontos do território, sem identificar pessoas.
