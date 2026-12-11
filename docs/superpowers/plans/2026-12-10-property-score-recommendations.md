# Property Score Recommendations Implementation Plan

**Goal:** Add optional user-weighted value, affordability, commute, and total-rent factors with evidence and data confidence in listing details.

**Architecture:** Keep each user’s Buy and Rent score weights inside its existing search configuration. New dimensions default to zero weight so legacy rankings remain stable; they only score when the required property data is available. Enrich listings from the current user’s collected inventory and label estimates as asking-price or distance-based context.

**Tech Stack:** Python scoring and listing enrichment; Vue search settings and listing details.

**Spec:** `docs/research/property-scoring-attributes.md`

## Global Constraints

- Preserve existing score weights and scores unless a user enables one of the new factors.
- Do not infer missing data as a positive match or a negative property attribute.
- Market comparisons use similar asking listings from that user’s collection, never call them sold-price valuations.
- Keep existing regional risk data as sourced review facts, not automatic penalties.

## Review Focus

- Legacy saved score weights must normalize with new zero-weight factors.
- Rent must never score Buy affordability, and Buy must never score Rent monthly total.
- Missing charges, coordinates, estimates, or too few comparables must omit that factor and rescale active weights.
- Duplicate portal offers must not inflate comparable sample counts.
- Distance-based commute estimates must not be presented as route or transit times.

### Task 1: Add optional weighted factors

**Files:** `src/buyer/search_config.py`, `src/buyer/property_scoring.py`, `src/buyer/property_explanation.py`, `frontend/src/components/BuySearchSettings.vue`, `frontend/src/views/RentSearch.vue`, `frontend/src/views/Settings.vue`.

- Add `market_value`, `commute`, `affordability`, and `monthly_total` weights with zero defaults.
- Merge defaults into old saved configs; reject unknown keys and require all configured weights to total 100.
- Score only active, available factors; normalize their contributions to 100 points.
- Make Buy affordability and Rent monthly total mode-specific.
- Expose the new weights in the corresponding per-search settings.

### Task 2: Enrich comparable and confidence evidence

**Files:** `src/buyer/listing_reader.py`, `src/buyer/property_scoring.py`, `src/buyer/commute.py`.

- Build same-user, same-postcode, same-type comparable sets with similar area and bedroom count; use at least three non-duplicate peers.
- Expose subject €/m², median peer €/m², percentile score, and peer count.
- Calculate affordability and commute before scoring; show commute as a distance-based estimate.
- Report known and missing key listing fields separately from desirability.

### Task 3: Explain total cost and score evidence in the UI

**Files:** `frontend/src/components/DetailPanel.vue`, `frontend/src/components/PropertyCard.vue`, `frontend/src/views/scorePresentation.js`, `frontend/src/components/HelpModal.vue`.

- Show comparable context, sample size, purchase cash fit, and Rent plus reported charges.
- Say when Rent charges are unavailable; never describe that as a total cost.
- Show data completeness and clarify that regional/legal/flood facts are review flags, not score penalties.
- Replace stale bonus/penalty score copy with the active weighted-factor explanation.

## Verification

- Do not add or run tests in this task.
- Run `git diff --check` and let the existing GitHub Actions image build/deploy workflow validate the shipped revision.
