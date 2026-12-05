# Metadata bridge between GitHub and bio.tools: analysis

Analysis of the studies of a metadata bridge between GitHub and
[bio.tools](https://bio.tools). The data is downloaded from Zenodo:
[10.5281/zenodo.24850806](https://doi.org/10.5281/zenodo.24850806).

## Run

Requires
Python 3.12 or later,
[Poetry](https://python-poetry.org), and
[Quarto](https://quarto.org).

```bash
poetry install
poetry run quarto render analysis.qmd
```
