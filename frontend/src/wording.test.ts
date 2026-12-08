import { describe, expect, it } from 'vitest'

// Every UI source file (not tests), as text.
const sources = import.meta.glob(['./**/*.{ts,tsx}', '!./**/*.test.{ts,tsx}', '!./test/**'], { query: '?raw', import: 'default', eager: true }) as Record<string, string>

describe('UI wording (05_UI, CLAUDE.md rule 5)', () => {
  it('scans the source files', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(20)
  })

  it.each(Object.entries(sources))('%s has no guilt wording and no ground-truth labels', (_, text) => {
    expect(text).not.toMatch(/fraudster|guilty|criminal|launderer/i)
    // label fields; the fixed limitation text may still say the data is synthetic money-laundering data
    expect(text).not.toMatch(/is_?laundering|typology|attempt_?id|ground.?truth/i)
  })
})
