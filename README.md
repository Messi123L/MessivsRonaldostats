# Messi vs Ronaldo

A static site in `site/`. Netlify serves that folder, so there is no build step.

- `template.html` is the page's source. Edit this file, not `site/index.html`.
- `update.py` downloads the statistics, checks them against the career totals and rebuilds `site/`.
- `.github/workflows/update.yml` runs `update.py` every morning and commits any change.

Statistics come from [messivsronaldo.app](https://www.messivsronaldo.app/). This is an independent fan project.
