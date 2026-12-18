# Metadata bridge between GitHub and bio.tools: analysis

Analysis of the studies of a [metadata bridge](https://doi.org/10.5281/zenodo.24595831) between GitHub and
[bio.tools](https://bio.tools). The data is downloaded from Zenodo:
[10.5281/zenodo.24850806](https://doi.org/10.5281/zenodo.24850806).

## Run

Requires Python 3.12 or later,
[Poetry](https://python-poetry.org), and
[Quarto](https://quarto.org).

```bash
poetry install
poetry run quarto render analysis.qmd
```

## bio.tools statistics

`analysis.qmd` counts the bio.tools entries added on or before `BIOTOOLS_DATE`, by repository provider.
To run the count on its own, for any date:

```bash
poetry run python fetch_biotools_stats.py 2026-12-17
```

Use `--providers GitHub GitLab` to choose from GitHub, GitLab, Codeberg and Bitbucket (default: all).
The entries are fetched on every run, which takes a few minutes for a recent date.
The same goes for rendering `analysis.qmd`.

An entry counts for a provider if its homepage, or a link of type "Repository", is a repository
URL there. If the homepage and a repository link point to different providers, the entry is
counted as a conflict between those two providers instead.

bio.tools only serves the current version of each entry, so for a past
date the links are those of today, and entries deleted since then are missing.

## Contents

```
analysis.qmd              the analysis
analysis.html             the rendered analysis
fetch_biotools_stats.py   bio.tools entries per repository provider
```
