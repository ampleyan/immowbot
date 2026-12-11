<script setup>
const emit = defineEmits(['close'])

defineProps({
  version: { type: String, default: '' },
})
</script>

<template>
  <div class="help-backdrop" @click.self="emit('close')">
    <div class="help-modal">
      <div class="help-header">
        <span class="help-title">Help & What's New</span>
        <span v-if="version" class="help-version">v{{ version }}</span>
        <button class="help-close" @click="emit('close')">×</button>
      </div>

      <div class="help-body">

        <section class="help-section">
          <h3>What's new in v{{ version || '1.1.0' }}</h3>
          <ul>
            <li><strong>Alerts tab</strong> — new matches shown as scored cards with inline detail panel</li>
            <li><strong>Score circle</strong> — score shown as a circle on the listing photo (green ≥75, yellow 55–74, red &lt;55)</li>
            <li><strong>Translate selected</strong> — select listings and translate descriptions on demand; progress shown on the page</li>
            <li><strong>Score clarity</strong> — scores use the five weighted match factors below; parking, outdoor space, price changes, listing age, tenants and charges remain visible as separate facts.</li>
            <li><strong>New filters</strong> — score range, price range, construction year, max monthly charges, has parking, owner-occupied</li>
            <li><strong>Card badges</strong> — ↓ price reduced, tenant in place, €X/mo charges, 🅿 parking, floor in specs</li>
            <li><strong>JSON backups</strong> — full listing snapshot saved to <code>data/backups/</code> after each run</li>
            <li><strong>Delta scraping</strong> capped at 3 pages to avoid over-fetching</li>
          </ul>
        </section>

        <section class="help-section">
          <h3>Interface guide</h3>

          <h4>Search settings</h4>
          <ul>
            <li>Open <strong>Search settings</strong> from the Buy or Rent tab row. <strong>Save</strong> keeps your changes; <strong>Save and run search</strong> also starts a search.</li>
            <li><strong>Filters</strong> — postcodes, budget, property, energy and ranking. <strong>Sources</strong> — portals, pages and collection options.</li>
            <li><strong>Schedule and alerts</strong> — search automatically every day or every 2 days. New matches go to Alerts, and to Telegram once you add your chat ID under Manage → Notifications.</li>
          </ul>

          <h4>Active tab</h4>
          <ul>
            <li>Listings that pass your hard filters, sorted by score.</li>
            <li>Triage statuses: <strong>Pending → Interested → Contacted → Visit planned → Offer → Rejected</strong>.</li>
            <li>Use <strong>WHERE</strong> to filter by portal, postcode, EPC, price, score, year, parking, tenant status and more.</li>
            <li>Select listings for bulk delete, rescrape, comparison (up to 5), or translation.</li>
            <li>Click a card to open the detail panel inline — full gallery, description, score breakdown, pipeline, purchase estimate, price history, map.</li>
            <li>Arrow keys navigate between cards when a panel is open.</li>
          </ul>

          <h4>Alerts</h4>
          <ul>
            <li>Shows new listing matches since last cleared. The badge in the header shows how many are unread.</li>
            <li>Click a card to open its detail panel.</li>
            <li><strong>Clear all</strong> marks alerts as read — cleared alerts never reappear.</li>
          </ul>

          <h4>Lists tab</h4>
          <ul>
            <li>Save listings to named lists (Shortlist, To visit, etc.). A listing can be in multiple lists.</li>
          </ul>

          <h4>Pipeline tab</h4>
          <ul>
            <li>Overview of listings across all workflow statuses.</li>
          </ul>

          <h4>Dupe tab</h4>
          <ul>
            <li>Same property listed on multiple portals. Merge to keep the richer record.</li>
          </ul>

          <h4>History tab</h4>
          <ul>
            <li>Past collection runs with per-portal breakdown.</li>
          </ul>
        </section>

        <section class="help-section">
          <h3>Scoring</h3>
          <p>Listings first pass hard filters (postcode, type, price, surface, bedrooms, EPC, year). Those that fail show as "excluded".</p>
          <table class="help-table">
            <thead><tr><th>Component</th><th>Default weight</th><th>How it contributes</th></tr></thead>
            <tbody>
              <tr><td>Price headroom</td><td>30%</td><td>Higher for prices further below your maximum budget</td></tr>
              <tr><td>Surface area</td><td>25%</td><td>Reaches full credit at 125% of your minimum area</td></tr>
              <tr><td>Bedrooms</td><td>15%</td><td>Reaches full credit at 125% of your minimum bedrooms</td></tr>
              <tr><td>EPC</td><td>20%</td><td>A grades score highest; G scores zero</td></tr>
              <tr><td>Listing completeness</td><td>10%</td><td>Seven key listing fields are present</td></tr>
            </tbody>
          </table>
          <p>Configured preferences and listing completeness are included; their weights are rescaled to total 100. This keeps optional Rent filters from earning free points. Outdoor space, parking, price changes, listing age, tenants and charges remain separate facts and do not alter the match score. EPC describes energy performance, not green-finance eligibility.</p>
        </section>

      </div>
    </div>
  </div>
</template>
