# Vevnit Growth Intelligence

A persistent research and editorial intelligence workspace for Vevnit.

## Architecture
- Static mobile-first PWA served by GitHub Pages.
- Scheduled Python ingestion through GitHub Actions every two days, with manual workflow dispatch.
- Configurable RSS/Atom source registry, canonical URL deduplication and structured JSON archive.
- Explicit evidence labels and coverage/error reporting. Feed metadata is not treated as independently verified research.
- Future research-provider and Notion integrations must use GitHub Actions secrets; never expose credentials in browser code.

## Research areas
SEO, AEO, GEO, B2B SaaS content marketing, GTM engineering, organic acquisition, positioning, product marketing, case studies, benchmarks and content distribution.

## Current scope
The first version collects public RSS/Atom entries and preserves source metadata. It does not yet crawl full articles, independently verify claims, produce AI-generated deep briefings or write to Notion. Those capabilities require a configured provider and secure integration.

## Deployment
GitHub Pages is configured to deploy the repository root using `.github/workflows/pages.yml`. The scheduled refresh is `.github/workflows/refresh.yml`.

Run a refresh manually from **Actions → Refresh Vevnit Growth Intelligence → Run workflow**. The workflow also runs every two days. It commits new records to `data/`.

## Local preview
Run `python -m http.server 8000` in the repository root and open `http://localhost:8000`.

Deployment check: GitHub Pages is configured to build from the repository's GitHub Actions workflow.

Pages deployment workflow now separates artifact creation from deployment.
