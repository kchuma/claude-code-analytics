import { describe, expect, it } from 'vitest'
import { buildQuery } from './client'

describe('buildQuery', () => {
  it('skips undefined, null and empty-string values', () => {
    expect(buildQuery({ a: 'x', b: undefined, c: '', d: null, e: 0, f: false })).toBe(
      '?a=x&e=0&f=false',
    )
  })

  it('returns an empty string when nothing is set', () => {
    expect(buildQuery({})).toBe('')
    expect(buildQuery({ practice: undefined })).toBe('')
  })

  it('url-encodes values', () => {
    expect(buildQuery({ practice: 'Data Engineering' })).toBe('?practice=Data+Engineering')
  })
})
