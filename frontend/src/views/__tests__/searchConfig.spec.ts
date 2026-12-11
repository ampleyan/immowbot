import { describe, expect, it } from 'vitest'
import { DEFAULT_SCORE_WEIGHTS, apiErrorMessage, mergeScoreWeights, parsePostcodes, scoreWeightTotal } from '../../searchConfig.js'

describe('searchConfig', () => {
  it('default score weights total 100', () => {
    expect(scoreWeightTotal(DEFAULT_SCORE_WEIGHTS)).toBe(100)
  })
  it('merges saved weights over the defaults', () => {
    expect(mergeScoreWeights({ price: 50 }).surface_area).toBe(28)
    expect(mergeScoreWeights(null)).toEqual(DEFAULT_SCORE_WEIGHTS)
  })
  it('parses postcodes separated by commas and spaces', () => {
    expect(parsePostcodes('2000, 2018  2060,')).toEqual(['2000', '2018', '2060'])
  })
  it('reads the API detail or falls back', () => {
    expect(apiErrorMessage(new Error('{"detail":"weights must total 100"}'), 'x')).toBe('weights must total 100')
    expect(apiErrorMessage(new Error('boom'), 'fallback')).toBe('fallback')
  })
})
