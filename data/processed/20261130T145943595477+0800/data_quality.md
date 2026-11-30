# Data quality report

Generated: 2026-11-30T14:59:43.595619+08:00
Input SHA-256: `ab7ad1ecdf1524bd011a4ef24eb71b8e9f8397dc73f5ad11f4cf37b35a699faa`

Input observations: 1; cleaned: 1; quarantined: 0; unique cleaned listings: 1.

Valid rows marked observed; descriptive captured values only. Observations may repeat listings; no market-wide estimates or verified demand implied.

## Errors

None.

## Warnings

- row 2: evidence\_status=needs\_verification: metrics are not verified for screening
- row 2: missing marketplace evidence: price\_php, rating, review\_count, sales\_indicator, seven\_day\_trend\_pct, conversion\_rate\_pct, seller\_count
- row 2: demand evidence missing; absence of sales information is not a rejection
- row 2: conversion unknown: no authorized measured conversion
- row 2: seven-day trend unknown: comparable time-series evidence required
- row 2: competition unknown: no scoped seller count

## Screening

- LISTING-cb159a8a236a: requires_further_research; demand=UNKNOWN, trend=UNKNOWN, conversion=UNKNOWN, competition=UNKNOWN
