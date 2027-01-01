# Catalog API

The catalog is a static, read-only snapshot of public repositories owned by
`aisvn-data`. Its JSON response follows the Catalog API v1 schema.

## Endpoint

```http
GET https://aisvn-data.github.io/catalog/api/v1/catalog.json
GET https://aisvn-data.github.io/catalog/api/v1/contributions.json
GET https://aisvn-data.github.io/catalog/api/v1/status.json
```

The endpoint returns JSON and requires no authentication. The schema is
published at
[`/api/v1/openapi.yaml`](https://aisvn-data.github.io/catalog/api/v1/openapi.yaml).

## Response overview

The top-level object includes:

| Property | Description |
| --- | --- |
| `schema_version` | Catalog data format version; currently `1`. |
| `api_spec` | URL of the upstream Catalog API specification. |
| `generated_at` | UTC time when this snapshot was generated. |
| `account` | Cataloged GitHub account identity and URL. |
| `schedule` | Refresh cadence and configured cron expression. |
| `links` | Related catalog and specification paths. |
| `summary` | Repository counts and aggregate statistics. |
| `repositories` | Public repository records, newest-created first. |
| `sources` | Status and provenance of source data. |

`/api/v1/contributions.json` publishes yearly and monthly GitHub contribution
totals, active days, and streaks. `/api/v1/status.json` publishes Pages build
metadata, including the current release tag when available.

Each repository record includes its name and GitHub URL, description, default
branch, timestamps, size, stars, forks, open issues, primary language, license,
topics, archive/fork/Pages flags, and default-branch commit count. The complete
field requirements and types are in the OpenAPI specification.

## Example

```sh
curl -fsS https://aisvn-data.github.io/catalog/api/v1/catalog.json |
  python3 -c 'import json,sys; c=json.load(sys.stdin); print(c["summary"])'
```

## Data notes

- Private repositories are excluded.
- Repository metadata and commit counts are read from the GitHub REST API.
- Commit counts refer to the current default branch. Empty repositories report
  zero commits.
- Release versions use the latest GitHub release tag, falling back to the
  repository's most recent tag. Repositories without either remain `null`.
- The published snapshot is refreshed monthly and on pushes to `main`. A
  manual workflow run and version-tag push can also refresh it.
