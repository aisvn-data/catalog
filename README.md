# aisvn-data Repository Catalog

This repository publishes a browsable catalog of the public repositories owned
by [`aisvn-data`](https://github.com/aisvn-data) and a static JSON API
compatible with [Catalog API v1](https://kreier.github.io/catalog/api/v1/openapi.yaml).

## API

- [`/api/v1/catalog.json`](https://aisvn-data.github.io/catalog/api/v1/catalog.json) — repository inventory and summary.
- [`/api/v1/openapi.yaml`](https://aisvn-data.github.io/catalog/api/v1/openapi.yaml) — OpenAPI 3.1 specification for the supported catalog endpoint.

The payload contains public repositories only. It is refreshed monthly and on
pushes to `main` by GitHub Actions. Commit counts refer to each repository's
default branch.

## Local build

```sh
GITHUB_TOKEN="$(gh auth token)" python3 scripts/build_catalog.py --owner aisvn-data --output-dir _site
```

The script uses only the Python standard library. The workflow publishes
`index.html` and the generated API files to GitHub Pages.
