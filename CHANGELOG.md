# Changelog

Notable changes to this project are documented here.

## [0.2.0] - 2027-01-01

### Added

- Published all-years contributions at `/api/v1/contributions.json`.
- Published Pages build metadata at `/api/v1/status.json`, including the
  version detected from the latest Git tag.
- Populated repository version fields from the latest release or tag.
- Fetched full Git history for status metadata and deployed the version
  identified by the latest tag.

## [0.1.0] - 2027-01-01

Initial release.

### Added

- Browsable GitHub Pages catalog for public `aisvn-data` repositories.
- Static Catalog API v1 JSON endpoint and OpenAPI 3.1 specification.
- GitHub Actions workflow for monthly, push-triggered, and manual publication.
- Python standard-library builder for repository metadata and default-branch
  commit counts.
- Project and API documentation.
