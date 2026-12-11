# Property scoring attributes for Belgium

## Recommendation

Keep hard requirements as filters. Score the remaining listings with separate Buy and Rent preference weights, and show each contribution. Treat uncertain or missing portal data as unknown; do not silently turn it into a perfect score or a penalty. Keep legal, safety, and location-risk checks as sourced review flags until the app has reliable official data for the exact property.

## High-value attributes

| Attribute | Buy | Rent | Immowbot status |
| --- | --- | --- | --- |
| Total cost | Estimate acquisition cash needed and affordability, not asking price alone. | Compare rent plus disclosed recurring charges; distinguish fixed charges from advances based on actual costs. | Purchase estimate already exists. `monthly_charges` is extracted inconsistently; utilities are generally not known. |
| Location fit | Score user-configured commute destinations and travel mode. | Same; convenience can matter more than a small rent difference. | `commute_estimate` and destination preferences exist, but its minutes are straight-line estimates, not route or transit journey times. Label them as estimates or improve routing before assigning much weight. |
| Size and layout | Usable floor area, bedrooms, bathrooms, and functional layout. | Same, with optional minimums and household needs. | Area, bedrooms, bathrooms, floor, and many unnormalized details are collected across portals. Coverage and definitions vary. |
| Energy and renovation | EPC can affect energy use and, in some regions/cases, obligations. Pair it with documented renovation work and likely capex; do not use building age alone as a renovation proxy. | EPC and heating type can help compare energy risk, but actual bills depend on household and usage. | EPC, heating type, construction year, and renovation year are collected unevenly. An EPC label is not a financing-eligibility result. |
| Market value | Compare €/m² with recent, similar homes and disclose comparable count and recency. | Compare rent with comparable units and use rent/m² as context. | Rent comparables are already used for the investment yield calculation. A postcode asking-price average is not equivalent to a recent sold-price valuation. |
| Condition and amenities | Documented condition, outdoor space, parking, solar panels, and building charges can matter, but are personal preferences or costs rather than universal bonuses. | Same, plus included appliances/furnishing and move-in timing when reliably known. | Some are structured fields; condition can be inferred from descriptions, and detail completeness varies by portal. |

## Suggested scoring approach

1. **Buy:** put budget and total acquisition affordability first; then area/layout, condition or renovation need, commute/location, EPC/energy, and optional amenities. Allow the user to change weights. The exact starting percentages are a preference choice, not something official statistics can determine.
2. **Rent:** prioritize total recurring cost (rent plus disclosed charges), commute, space/layout, energy/heating, and availability/lease fit. Keep EPC, charges, and lease terms visible as separate reasons.
3. Use a market-comparison component only when there are enough close, recent comparables. Prefer recorded transactions for value where available; treat municipality-level medians as context rather than a precise value for one property.
4. Keep a separate **data confidence** indicator. Missing EPC, charges, or renovation evidence should trigger “unknown / verify,” not automatically lower the match score. Do not mix confidence with desirability.

## Important review flags, not automatic points

- **Flood exposure:** use the relevant regional official map and preserve its risk category and source date. Flanders’ Waterinfo layers distinguish actual and potential flood-prone areas and describe risk-map relevance to insurance; a postcode-only penalty would be too coarse.
- **Legal and technical due diligence:** for Flanders, check whether a pre-2001 building has the required asbestos certificate, the electrical inspection, soil certificate, and renovation obligation. These are document checks, not facts reliably inferred from listing copy. Rules and obligations differ across Belgian regions.
- **Apartment building costs and condition:** request common-building costs, reserve fund, major works, and co-ownership documents. A listing’s advertised monthly charges may not tell the whole cost picture.

## Source notes

- [Statbel — Real Estate](https://statbel.fgov.be/en/themes/housing/real-estate): publishes municipality-level median sale prices by property type. Its price statistics use registered sale deeds, which makes these more appropriate for market context than asking-price-only listing averages, but still too coarse for exact property valuation.
- [Statbel — Sales of real estate open data](https://statbel.fgov.be/en/open-data/sales-real-estate-belgium-according-nature-property-land-register): describes transaction distributions by geography and property type. The downloadable historical dataset linked there ends in 2017, so use the current Statbel tables for up-to-date context.
- [Flanders — Renovation obligation for residential buildings](https://www.vlaanderen.be/en/moving-housing-and-energy/renovation-obligation-for-residential-buildings): explains the current E/F purchase-triggered obligation and target timeline. This source is specific to Flanders; do not apply its rule to every Belgian region.
- [Flanders — Waterinfo map layers](https://waterinfo.vlaanderen.be/default.aspx?KL=en&path=NL%2FAlgemene_Info%2FWat): defines actual and potential flood-prone areas, recently flooded areas, and flood-risk maps.
- [Brussels-Capital Region — Steps in renting and leasing](https://be.brussels/en/housing/rental/steps-renting-and-leasing): says rental information should include the rent, individual meters, an estimate/list of charges, energy certificate, and whether charges are fixed or based on actual costs; also explains that lease type and duration affect terms. Scope is Brussels.
- [Notaris.be — Buying a home: what steps does it involve?](https://www.notaris.be/sites/default/files/files/2025-12/immo-buying-a-home-what-steps-does-it-involve-notaris-be-version_0.pdf): due-diligence topics include co-ownership/building management, tenancy, soil contamination, energy performance, and urban-planning information.
- [OVAM — When is an asbestos certificate required?](https://ovam.vlaanderen.be/heb-ik-een-asbestattest-nodig): describes the Flemish certificate requirement for buildings built before 2001 and stresses that later renovation does not by itself establish whether asbestos is present.

## Codebase cross-check

The current Buy score in `src/buyer/property_scoring.py` uses price, surface area, bedrooms, EPC, and listing completeness. The app already has a purchase estimate (`src/buyer/purchase_calculator.py`), rental comparables in the investment score, commute destinations (`src/buyer/commute.py`), and several scraped fields including bathrooms, floor, heating type, renovation year, charges, parking, terrace, garden, solar panels, and coordinates. The most useful next score additions are therefore to bring the existing Buy affordability estimate and user-specific commute preference into the match explanation, then improve comparable quality and data-confidence reporting before adding many new scraped features.
