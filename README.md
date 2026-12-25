# Messi vs Ronaldo

A static site in `site/`, served by GitHub Pages at https://messi123l.github.io/MessivsRonaldostats/.

- `template.html` is the page's source. Edit this file, not `site/index.html`.
- `update.py` downloads the statistics, checks them against the career totals and rebuilds `site/`.
- `.github/workflows/update.yml` runs `update.py` every morning, commits any change and publishes `site/`.

Statistics come from [messivsronaldo.app](https://www.messivsronaldo.app/). This is an independent fan project.
