import { Link } from 'react-router-dom'

import { buttonClass } from '../components/ui/Button'
import { useDocumentTitle } from '../hooks/useDocumentTitle'

export default function NotFound() {
  useDocumentTitle('Page not found')
  return (
    <main id="main" className="flex min-h-screen flex-col items-center justify-center px-4 text-center">
      <p className="text-sm font-semibold text-accent-700">404</p>
      <h1 className="mt-2 text-2xl font-semibold text-ink-900">Page not found</h1>
      <p className="mt-2 text-ink-600">The page you were looking for does not exist.</p>
      <Link to="/" className={buttonClass('primary', 'md', 'mt-6')}>Go home</Link>
    </main>
  )
}
