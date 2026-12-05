import { lazy, Suspense, useEffect, type ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'

import { serverMonitor } from './api/http'
import { AppLayout } from './components/layout/AppLayout'
import { ServerStatusBanner } from './components/layout/ServerStatusBanner'
import { Spinner } from './components/ui/primitives'
import { useAuth } from './lib/auth'
import AuthPage from './pages/Auth'
import Landing from './pages/Landing'
import NotFound from './pages/NotFound'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Resumes = lazy(() => import('./pages/Resumes'))
const Jobs = lazy(() => import('./pages/Jobs'))
const Tracker = lazy(() => import('./pages/Tracker'))
const Interview = lazy(() => import('./pages/Interview'))

function RequireAuth({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  return <>{children}</>
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return user ? <Navigate to="/dashboard" replace /> : <>{children}</>
}

const pageFallback = (
  <div className="flex justify-center py-24 text-ink-600"><Spinner label="Loading page" /></div>
)

export default function App() {
  // Start waking the API as soon as anyone opens the site.
  useEffect(() => {
    serverMonitor.ensureAwake().catch(() => undefined)
  }, [])

  return (
    <BrowserRouter>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:shadow-lg focus-ring">
        Skip to content
      </a>
      <ServerStatusBanner />
      <Suspense fallback={pageFallback}>
        <Routes>
          <Route path="/" element={<PublicOnly><Landing /></PublicOnly>} />
          <Route path="/login" element={<PublicOnly><AuthPage mode="login" /></PublicOnly>} />
          <Route path="/signup" element={<PublicOnly><AuthPage mode="signup" /></PublicOnly>} />
          <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/resumes" element={<Resumes />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/tracker" element={<Tracker />} />
            <Route path="/interview" element={<Interview />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  )
}
