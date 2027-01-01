# aisvn-data Repository Catalog

This project publishes a browsable catalog of the public repositories owned by
[`aisvn-data`](https://github.com/aisvn-data), along with a static JSON API
compatible with [Catalog API v1](https://kreier.github.io/catalog/api/v1/openapi.yaml).

## Live catalog

- [Browse repositories](https://aisvn-data.github.io/catalog/)
- [Catalog JSON](https://aisvn-data.github.io/catalog/api/v1/catalog.json)
- [Contributions JSON](https://aisvn-data.github.io/catalog/api/v1/contributions.json)
- [Build status JSON](https://aisvn-data.github.io/catalog/api/v1/status.json)
- [OpenAPI 3.1 specification](https://aisvn-data.github.io/catalog/api/v1/openapi.yaml)

The catalog contains public repositories only. It is refreshed on pushes to
`main` and monthly at 05:00 UTC on the first day of the month. Repository
commit counts cover each repository's default branch.

## API

The read-only API exposes these endpoints:

```http
GET https://aisvn-data.github.io/catalog/api/v1/catalog.json
GET https://aisvn-data.github.io/catalog/api/v1/contributions.json
GET https://aisvn-data.github.io/catalog/api/v1/status.json
```

The catalog response contains public repository records, including the latest
release or tag when available. Contributions include yearly/monthly totals and
streaks from GitHub GraphQL; status includes the latest build metadata and the
release tag detected by `kreier/status-api`. All payloads use `schema_version`
`1`; the OpenAPI file describes their response shapes. Some repository fields
are unavailable from the public GitHub API and are returned as `null` or empty
values.

For field definitions and example usage, see [API documentation](docs/api.md).

## Build locally

Requirements: Python 3.10+. The builder uses only the Python standard
library. A GitHub token is required for GraphQL contribution data; it needs no
write permissions because the catalog reads public data.

```sh
export GITHUB_TOKEN="$(gh auth token)"
python3 scripts/build_catalog.py --owner aisvn-data --output-dir _site
```

The script writes `_site/api/v1/catalog.json` and
`_site/api/v1/contributions.json`. To change the published refresh schedule in
the generated metadata, pass a cron expression with `--schedule-cron`.

## Deployment

GitHub Actions builds and deploys the site to GitHub Pages when `main` changes,
a `v*` release tag is pushed, monthly, or when manually triggered from the
Actions tab. It generates catalog, contributions, and status JSON during each
deployment.

## Release history and license

See [CHANGELOG.md](CHANGELOG.md) for release notes. The project is distributed
under the [Apache License 2.0](LICENSE).
