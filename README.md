# aisvn-data Repository Catalog

This project publishes a browsable catalog of the public repositories owned by
[`aisvn-data`](https://github.com/aisvn-data), along with a static JSON API
compatible with [Catalog API v1](https://kreier.github.io/catalog/api/v1/openapi.yaml).

## Live catalog

- [Browse repositories](https://aisvn-data.github.io/catalog/)
- [Catalog JSON](https://aisvn-data.github.io/catalog/api/v1/catalog.json)
- [OpenAPI 3.1 specification](https://aisvn-data.github.io/catalog/api/v1/openapi.yaml)

The catalog contains public repositories only. It is refreshed on pushes to
`main` and monthly at 05:00 UTC on the first day of the month. Repository
commit counts cover each repository's default branch.

## API

The read-only API exposes one endpoint:

```http
GET https://aisvn-data.github.io/catalog/api/v1/catalog.json
```

The response contains the account, generation time, refresh schedule, aggregate
statistics, and repository records. `schema_version` is `1`; the OpenAPI file
describes the response shape. Some fields are unavailable from the public
GitHub API and are returned as `null` or empty values. The `data_source` field
identifies where each record came from.

For field definitions and example usage, see [API documentation](docs/api.md).

## Build locally

Requirements: Python 3.10+. The builder uses only the Python standard
library. An optional GitHub personal access token increases the API rate limit;
it needs no write permissions because the catalog reads public data.

```sh
export GITHUB_TOKEN="$(gh auth token)"
python3 scripts/build_catalog.py --owner aisvn-data --output-dir _site
```

The script writes `_site/api/v1/catalog.json`. To change the published refresh
schedule in the generated metadata, pass a cron expression with
`--schedule-cron`.

## Deployment

GitHub Actions builds and deploys the site to GitHub Pages when `main` changes,
monthly, or when manually triggered from the Actions tab. The workflow copies
`index.html` and the OpenAPI specification into the Pages artifact and
generates the catalog JSON at deployment time.

## Release history and license

See [CHANGELOG.md](CHANGELOG.md) for release notes. The project is distributed
under the [Apache License 2.0](LICENSE).
