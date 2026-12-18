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
            <li><strong>Score factors</strong> — Buy and Rent can weight comparable value, commute, affordability, and total rent separately. New factors start at 0% until you adjust the weights.</li>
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
              <tr><td>Price headroom</td><td>33%</td><td>Buy earns full budget points at 25% below the cap. Rent earns points in proportion to the amount below the cap.</td></tr>
              <tr><td>Surface area</td><td>28%</td><td>Reaches full credit at 125% of your minimum area</td></tr>
              <tr><td>Bedrooms</td><td>17%</td><td>Buy earns full credit at your bedroom target. Rent earns full credit at 125% of its target.</td></tr>
              <tr><td>EPC</td><td>20%</td><td>A grades score highest; G scores zero</td></tr>
                            <tr><td>Value vs similar listings</td><td>Optional · 0%</td><td>Asking €/m² percentile among at least 3 similar listings in your collection</td></tr>
              <tr><td>Commute proximity</td><td>Optional · 0%</td><td>Distance-based estimate for your saved destinations, not route timing</td></tr>
              <tr><td>Cash affordability</td><td>Optional · 0%</td><td>Estimated available cash compared with the cash needed to buy</td></tr>
              <tr><td>Rent + charges</td><td>Optional · 0%</td><td>Rent plus reported charges against your separate total-cost cap</td></tr>
            </tbody>
          </table>
          <p>Data completeness is shown separately as the number of key fields provided and does not change match desirability. Enabled factors with available data are rescaled to total 100. Missing optional data is omitted rather than treated as a perfect or poor match. Comparisons use current asking listings from your own collection, not confirmed sale prices. Set a separate maximum total monthly cost to use Rent + charges scoring. Outdoor space, parking, price changes, listing age, tenants and charges remain separate facts unless you choose the Rent + charges factor. EPC describes energy performance, not green-finance eligibility.</p>
        </section>

      </div>
    </div>
  </div>
</template>
