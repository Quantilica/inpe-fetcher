# inpe-fetcher

[![CI](https://github.com/Quantilica/inpe-fetcher/actions/workflows/test.yml/badge.svg)](https://github.com/Quantilica/inpe-fetcher/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)

Coletor e conversor Lake Hive dos **focos de queimadas** do Programa Queimadas do Instituto Nacional de Pesquisas Espaciais (INPE) (`inpe`). Parte do ecossistema [Quantilica](https://quantilica.com).

O INPE publica os focos de calor detectados por satélite em CSV, num servidor com listagem de diretório: um arquivo por mês (até 389 MB), um por dia e um por ano (de 2 a 112 MB), desde 1998. O pacote lê a listagem, baixa o que mudou e junta mensal e diário num lake sem repetir foco. A fonte regrava arquivos já publicados; o pacote só guarda uma versão nova quando o dado mudou.

## Instalação

### Via CLI Quantilica (recomendado)

```bash
quantilica install inpe
```

Para instalar com suporte à conversão para o Lake Hive (Parquet):

```bash
quantilica install inpe --extra analysis
```

### Como biblioteca Python

```bash
uv add inpe-fetcher --index https://index.quantilica.com/simple/
uv add 'inpe-fetcher[analysis]' --index https://index.quantilica.com/simple/
```

### Verificar a procedência

Os wheels e sdists das releases têm atestação de build (SLSA, assinada pelo workflow de release deste repositório). Para conferir um arquivo baixado:

```bash
gh attestation verify <arquivo>.whl --repo Quantilica/inpe-fetcher
```

## Datasets

| Dataset | Conteúdo | Desde |
|---|---|---|
| `focos` | Focos de queimadas com identificador (`identificador_foco`), município, bioma e potência radiativa: o mensal e, no mês aberto, os diários que o mensal ainda não traz | 2023-01 |
| `focos-historico` | Focos de todos os satélites, sem identificador do foco, um arquivo por ano | 1998 a 2022 |

A documentação de cada dataset (variáveis, cuidados de uso, exemplos) está em [`docs/`](docs/README.md). O comando `list` mostra também o que a fonte publica e o pacote ainda não coleta (o anual do satélite de referência e as pastas da América do Sul).

### Contrato de colunas

Cada dataset do lake tem um contrato de colunas, um arquivo `contratos/<dataset_id>.columns.toml` empacotado com o fetcher. Ele é a fonte única de nomes e tipos: diz o nome da coluna no lake, o nome dela na fonte, o tipo e a descrição e a unidade que alimentam a documentação. O conversor o lê por `inpe_fetcher.lake.contrato(dataset_id)` e o rodapé de cada Parquet registra `quantilica.schema_version`, a versão e o SHA-256 do contrato.

- Uma coluna do CSV que o contrato não declara faz a conversão falhar, com o nome da coluna na mensagem; mais de 0,1% de valores fora do tipo numa coluna também.
- O `-999` de `numero_dias_sem_chuva` e `risco_fogo` fica como número: o contrato não o declara como nulo.
- Mudar o contrato (versão ou conteúdo) faz o próximo `convert` reconverter os arquivos, sem `--force`.

## Uso via CLI

```bash
# Catálogo completo, lido da listagem da fonte, com o que baixa e o que não baixa
quantilica inpe list

# Verificar o que mudou na fonte, sem baixar
quantilica inpe check

# Baixar o mensal e o diário do Brasil e o anual de todos os satélites
quantilica inpe sync -o /data/inpe

# Só uma família (mensal, diario ou anual)
quantilica inpe sync diario -o /data/inpe

# Converter o bruto para o Lake Hive (Parquet particionado por ano e mês)
quantilica inpe convert -i /data/inpe -o /data/lake
```

## Como o pacote trata a regravação

- Depois de cada download, o conteúdo normalizado do arquivo (sem BOM, sem diferença de quebra de linha, dentro do ZIP) é comparado com o da versão anterior. Se o dado é o mesmo, o arquivo novo é descartado e o lake não reconverte nada (`skipped`).
- O mês em curso é conferido a cada 12 horas e o diário a cada hora. Mês, ano ou dia fechados com o mesmo tamanho na fonte só são conferidos de novo depois de 30 dias.
- O ritmo é de uma requisição por segundo ao servidor, com duas transferências ao mesmo tempo e pausa do host inteiro depois de um 429.

## Dados pessoais

Os arquivos descrevem focos de calor em pontos do território; não identificam pessoas.

## Licença

Distribuído sob licença MIT. Consulte [LICENSE](LICENSE) para mais detalhes. Os dados são publicados pelo INPE.
