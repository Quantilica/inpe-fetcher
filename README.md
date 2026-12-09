# inpe-fetcher

[![CI](https://github.com/Quantilica/inpe-fetcher/actions/workflows/test.yml/badge.svg)](https://github.com/Quantilica/inpe-fetcher/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)

Coletor e conversor Lake Hive para dados abertos de **Instituto Nacional de Pesquisas Espaciais - Programa Queimadas** (`inpe`), parte do ecossistema [Quantilica](https://quantilica.com).

## Instalação

### Via CLI Quantilica (recomendado)

```bash
quantilica install inpe
```

Para instalar com suporte à conversão Parquet Lake:

```bash
quantilica install inpe --extra analysis
```

### Como biblioteca Python

```bash
uv add inpe-fetcher --index https://index.quantilica.com/simple/
```

Com o extra de análise analítica:

```bash
uv add 'inpe-fetcher[analysis]' --index https://index.quantilica.com/simple/
```

### Verificar a procedência

Os wheels e sdists das releases têm atestação de build (SLSA, assinada pelo workflow de release deste repositório). Para conferir um arquivo baixado:

```bash
gh attestation verify <arquivo>.whl --repo Quantilica/inpe-fetcher
```

## Uso via CLI

```bash
# Listar conjuntos disponíveis
quantilica inpe list

# Verificar novos arquivos e frescor
quantilica inpe check

# Sincronizar arquivos para o diretório local bruto
quantilica inpe sync -o /data/inpe

# Converter acervo bruto para o Universal Hive Parquet Lake
quantilica inpe convert /data/inpe /data/lake
```

## Licença

Distribuído sob licença MIT. Consulte [LICENSE](LICENSE) para mais detalhes.
