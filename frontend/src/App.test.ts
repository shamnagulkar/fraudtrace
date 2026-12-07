import { describe, expect, it } from 'vitest'
import App from './App'

// M0 smoke test: the root component module loads. Real component tests come in M7.
describe('App', () => {
  it('exports a React component', () => {
    expect(typeof App).toBe('function')
  })
})
