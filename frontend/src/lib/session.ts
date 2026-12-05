import type { User } from '../api/types'

// The access token lives in localStorage so a refresh keeps the session.
// Trade-off: readable by any script on the page, so XSS would expose it;
// the app renders no user HTML and tokens expire after 24 hours.
const TOKEN_KEY = 'careerflow.token'
const USER_KEY = 'careerflow.user'

type Listener = () => void
const listeners = new Set<Listener>()

export const session = {
  token(): string | null {
    return localStorage.getItem(TOKEN_KEY)
  },
  user(): User | null {
    const raw = localStorage.getItem(USER_KEY)
    if (!raw) return null
    try {
      return JSON.parse(raw) as User
    } catch {
      return null
    }
  },
  save(token: string, user: User): void {
    localStorage.setItem(TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, JSON.stringify(user))
    listeners.forEach((fn) => fn())
  },
  clear(): void {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    listeners.forEach((fn) => fn())
  },
  subscribe(fn: Listener): () => void {
    listeners.add(fn)
    return () => listeners.delete(fn)
  },
}
