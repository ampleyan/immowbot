// Shared rules for the Buy and Rent search settings forms. Backend twin: src/buyer/search_config.py.
export const DEFAULT_SCORE_WEIGHTS: Record<string, number> = {
  price: 33, surface_area: 28, bedrooms: 17, epc: 22,
  market_value: 0, commute: 0, affordability: 0, monthly_total: 0,
}
export const EPC_GRADES = ['A++', 'A+', 'A', 'B', 'C', 'D', 'E', 'F', 'G']

export function mergeScoreWeights(saved?: Record<string, number> | null) {
  return { ...DEFAULT_SCORE_WEIGHTS, ...(saved || {}) }
}

export function scoreWeightTotal(weights?: Record<string, unknown> | null) {
  return Object.values(weights || {}).reduce<number>((sum, value) => sum + Number(value || 0), 0)
}

export function parsePostcodes(text: unknown) {
  return String(text || '').split(/[\s,]+/).filter(Boolean)
}

// API errors arrive as a JSON string {detail}; anything else falls back to a plain message.
export function apiErrorMessage(error: { message: string }, fallback: string) {
  try {
    const { detail } = JSON.parse(error.message)
    return typeof detail === 'string' && detail ? detail : fallback
  } catch {
    return fallback
  }
}
