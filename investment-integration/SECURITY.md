# Security and Operational Boundaries

## Current release boundary

This repository path is an analytical integration workspace. It is not production fund infrastructure. It does not execute orders, accept subscriptions/redemptions, custody assets, calculate official investor NAV, or write to the five source applications.

## Data handling

- Source data is imported by explicit operator upload or fetched from documented read-only APIs.
- Every market mark must retain source, timestamp, currency and provenance classification.
- Live, delayed, historical, snapshot and simulated data must never be silently mixed.
- Mixed-currency portfolio and NAV calculations are rejected until an approved FX source, timestamp policy, conversion method and reconciliation process exist.
- CSV and API payloads are untrusted input. Validate schemas, numeric values, timestamps and identifiers before use.
- Do not place credentials, personal investor data or confidential holdings in Git.

## API controls

- Only HTTPS is allowed for remote source endpoints; HTTP is allowed only for localhost development.
- API paths are allowlisted and the client implements GET only.
- Redirects are blocked to prevent bearer-token forwarding to another host.
- Bearer tokens are optional per source and must be stored in Streamlit secrets, never source code.
- Responses are limited to 2 MB and must satisfy the versioned JSON envelope and provenance metadata.
- Source endpoints are not considered integrated until an authenticated read-only API has been implemented and verified.

## Financial controls

- Portfolio marks and return series are descriptive analytics, not trade instructions.
- The NAV bridge is marked CALCULATED · UNVERIFIED. It is not unitized NAV, fee equalization, investor capital accounting or official NAV production.
- Independent administrator, bank, custodian and broker reconciliations remain required.
- No multi-user authorization, investor-level row-level security or persistent production ledger is enabled in this release.

## Production release gates

Before production use, require:
1. Dedicated production database and documented backup/restore tests.
2. Authentication, authorization, tenant/fund/portfolio isolation and secrets rotation.
3. Immutable audit events, maker-checker approvals and reconciliation exception workflow.
4. Validated FX and market-data licensing/provenance controls.
5. Independent model validation, risk-limit governance and operational incident procedures.
6. Penetration testing, dependency scanning and security review.
7. Legal and regulatory review for the operating jurisdiction and business model.
