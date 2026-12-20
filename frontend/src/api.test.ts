import { describe, expect, it } from 'vitest'
import { percent, remaining } from './api'

describe('accountability formatting', () => {
  it('distinguishes expired and active deadlines', () => {
    expect(remaining(100, 100)).toBe('Deadline passed')
    expect(remaining(100 + 90000, 100)).toBe('1d 1h remaining')
    expect(remaining(100 + 600, 100)).toBe('0h 10m remaining')
  })
  it('distinguishes a missing denominator from a zero rate', () => {
    expect(percent(null)).toBe('—')
    expect(percent(0)).toBe('0%')
    expect(percent(.667)).toBe('67%')
  })
})
