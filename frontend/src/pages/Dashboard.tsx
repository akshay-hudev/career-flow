import { ArrowRight, Briefcase, FileText, ListChecks, MessageSquareText } from 'lucide-react'
import { Link } from 'react-router-dom'

import { JOB_STATUSES, type JobStatus } from '../api/types'
import { Alert } from '../components/ui/Alert'
import { buttonClass } from '../components/ui/Button'
import { Badge, Card, PageHeader, Skeleton } from '../components/ui/primitives'
import { ScoreMeter } from '../components/ui/ScoreMeter'
import { useResumes, useSavedJobs } from '../hooks/queries'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { useAuth } from '../lib/auth'
import { formatDate } from '../lib/format'
import { STATUS_LABEL } from './Tracker'

function Stat({ label, value, to, loading }: { label: string; value: number; to: string; loading: boolean }) {
  return (
    <Link to={to} className="group rounded-xl border border-ink-200 bg-white p-5 shadow-card transition-colors hover:border-ink-300 focus-ring">
      <p className="text-sm text-ink-600">{label}</p>
      {loading ? <Skeleton className="mt-2 h-8 w-12" /> : <p className="mt-1 text-3xl font-semibold tabular-nums text-ink-900">{value}</p>}
    </Link>
  )
}

export default function Dashboard() {
  useDocumentTitle('Dashboard')
  const { user } = useAuth()
  const resumes = useResumes()
  const saved = useSavedJobs()
  const jobs = saved.data ?? []
  const count = (status: JobStatus) => jobs.filter((j) => j.status === status).length
  const latest = resumes.data?.[0]
  const loading = resumes.isPending || saved.isPending

  return (
    <>
      <PageHeader title={`Hello, ${user?.name.split(' ')[0] ?? 'there'}`} description="Your resumes and applications at a glance." />
      {(resumes.isError || saved.isError) && (
        <Alert tone="error" className="mb-6">Some data could not be loaded. Refresh the page to try again.</Alert>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Resumes" value={resumes.data?.length ?? 0} to="/resumes" loading={loading} />
        <Stat label="Saved jobs" value={jobs.length} to="/tracker" loading={loading} />
        <Stat label="Applied" value={count('applied')} to="/tracker" loading={loading} />
        <Stat label="Interviewing" value={count('interviewing')} to="/tracker" loading={loading} />
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-5">
        <Card className="p-6 lg:col-span-3">
          <h2 className="font-semibold text-ink-900">Next step</h2>
          {loading ? (
            <Skeleton className="mt-4 h-16" />
          ) : !latest ? (
            <div className="mt-3">
              <p className="text-sm text-ink-600">Upload a PDF resume so listings can be ranked against it.</p>
              <Link to="/resumes" className={buttonClass('primary', 'md', 'mt-4')}>
                <FileText className="h-4 w-4" aria-hidden="true" /> Upload resume
              </Link>
            </div>
          ) : jobs.length === 0 ? (
            <div className="mt-3">
              <p className="text-sm text-ink-600">Search listings and rank them against <span className="font-medium text-ink-900">{latest.filename}</span>.</p>
              <Link to={`/jobs?resume=${latest.id}`} className={buttonClass('primary', 'md', 'mt-4')}>
                <Briefcase className="h-4 w-4" aria-hidden="true" /> Find jobs
              </Link>
            </div>
          ) : (
            <div className="mt-3 flex flex-wrap gap-3">
              <Link to="/tracker" className={buttonClass('primary')}><ListChecks className="h-4 w-4" aria-hidden="true" /> Update your tracker</Link>
              <Link to="/interview" className={buttonClass('secondary')}><MessageSquareText className="h-4 w-4" aria-hidden="true" /> Practise an interview</Link>
            </div>
          )}

          <h2 className="mt-8 font-semibold text-ink-900">Pipeline</h2>
          <ul className="mt-4 space-y-3">
            {JOB_STATUSES.map((status) => {
              const n = count(status)
              return (
                <li key={status} className="flex items-center gap-3 text-sm">
                  <span className="w-28 shrink-0 text-ink-700">{STATUS_LABEL[status]}</span>
                  <span className="h-2 flex-1 overflow-hidden rounded-full bg-ink-100" aria-hidden="true">
                    <span className="block h-full rounded-full bg-accent-600" style={{ width: jobs.length ? `${(n / jobs.length) * 100}%` : '0%' }} />
                  </span>
                  <span className="w-6 text-right tabular-nums text-ink-900">{n}</span>
                </li>
              )
            })}
          </ul>
        </Card>

        <Card className="p-6 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-ink-900">Latest resume</h2>
            <Link to="/resumes" className="flex items-center gap-1 rounded text-sm font-medium text-accent-700 hover:underline focus-ring">
              Manage <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
          {loading ? (
            <Skeleton className="mt-4 h-24" />
          ) : latest ? (
            <div className="mt-4 space-y-4">
              <div>
                <p className="truncate font-medium text-ink-900">{latest.filename}</p>
                <p className="text-sm text-ink-600">Uploaded {formatDate(latest.uploaded_at)}</p>
              </div>
              {latest.completeness_score != null && (
                <ScoreMeter value={latest.completeness_score} label="Section completeness" size="sm" />
              )}
              <div className="flex flex-wrap gap-1.5">
                {(latest.parsed_data?.skills ?? []).slice(0, 10).map((s) => <Badge key={s}>{s}</Badge>)}
              </div>
            </div>
          ) : (
            <p className="mt-4 text-sm text-ink-600">No resume yet.</p>
          )}
        </Card>
      </div>
    </>
  )
}
