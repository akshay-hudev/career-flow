import { AxiosError, AxiosHeaders, type AxiosResponse } from 'axios'

import { toApiError } from './http'

function axiosError(status: number | null, data?: unknown): AxiosError {
  const config = { headers: new AxiosHeaders() }
  const response = status === null ? undefined : ({ status, data, statusText: '', headers: {}, config } as AxiosResponse)
  return new AxiosError('failed', status === null ? 'ERR_NETWORK' : 'ERR_BAD_RESPONSE', config, null, response)
}

describe('toApiError', () => {
  it('maps the API error shape, including field errors and request id', () => {
    const err = toApiError(axiosError(422, {
      error: { code: 'validation_error', message: 'Some fields are invalid.', details: [{ field: 'password', issue: 'Too short' }] },
      request_id: 'abc12345',
    }))
    expect(err).toMatchObject({ status: 422, code: 'validation_error', message: 'Some fields are invalid.', requestId: 'abc12345' })
    expect(err.fieldErrors).toEqual({ password: 'Too short' })
  })

  it('gives a readable message when the network fails', () => {
    expect(toApiError(axiosError(null))).toMatchObject({ status: 0, code: 'network_error' })
  })

  it('does not leak raw bodies from non-API errors', () => {
    const err = toApiError(axiosError(502, '<html>Bad gateway</html>'))
    expect(err.code).toBe('http_error')
    expect(err.message).not.toContain('<html>')
  })
})
