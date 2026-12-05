import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { ExternalLink, ListChecks, Trash2 } from 'lucide-react'
import { useState } from 'react'
import toast from 'react-hot-toast'
import { Link } from 'react-router-dom'

import { api } from '../api/endpoints'
import type { ApiError } from '../api/http'
import { JOB_STATUSES, type JobStatus, type SavedJob } from '../api/types'
import { Alert } from '../components/ui/Alert'
import { Button, buttonClass } from '../components/ui/Button'
import { Dialog } from '../components/ui/Dialog'
import { inputClass } from '../components/ui/Field'
import { Card, EmptyState, PageHeader, Skeleton } from '../components/ui/primitives'
import { keys, useSavedJobs } from '../hooks/queries'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { formatDate, formatSalary } from '../lib/format'

export const STATUS_LABEL: Record<JobStatus, string> = {
  saved: 'Saved',
  applied: 'Applied',
  interviewing: 'Interviewing',
  offered: 'Offer',
  rejected: 'Closed',
}

function TrackerCard({ job, onDelete }: { job: SavedJob; onDelete: (j: SavedJob) => void }) {
  const queryClient = useQueryClient()
  const [notes, setNotes] = useState(job.notes ?? '')
  const update = useMutation({
    mutationFn: (body: { status: JobStatus; notes?: string | null }) => api.updateJob(job.id, body),
    onMutate: async (body) => {
      // Optimistic update so the card moves immediately.
      await queryClient.cancelQueries({ queryKey: keys.savedJobs })
      const previous = queryClient.getQueryData<SavedJob[]>(keys.savedJobs)
      queryClient.setQueryData<SavedJob[]>(keys.savedJobs, (old) => old?.map((j) => (j.id === job.id ? { ...j, ...body } : j)))
      return { previous }
    },
    onError: (e: ApiError, _body, ctx) => {
      queryClient.setQueryData(keys.savedJobs, ctx?.previous)
      toast.error(e.message)
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: keys.savedJobs }),
  })
  const salary = formatSalary(job.salary_min, job.salary_max)
  const statusId = `status-${job.id}`
  return (
    <Card className="p-4">
      <h3 className="font-medium leading-snug text-ink-900">{job.title}</h3>
      <p className="mt-0.5 text-sm text-ink-600">{[job.company, job.location].filter(Boolean).join(' · ')}</p>
      <p className="mt-1 text-xs text-ink-600">
        {[salary, job.match_score != null && `Match ${Math.round(job.match_score)}/100`, `Saved ${formatDate(job.saved_at)}`,
          job.applied_at && `Applied ${formatDate(job.applied_at)}`].filter(Boolean).join(' · ')}
      </p>
      <label htmlFor={statusId} className="mt-3 block text-xs font-medium text-ink-700">Status</label>
      <select id={statusId} className={clsx(inputClass, 'mt-1 py-1.5')} value={job.status}
        onChange={(e) => update.mutate({ status: e.target.value as JobStatus })}>
        {JOB_STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
      </select>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer rounded font-medium text-accent-700 focus-ring">Notes{job.notes ? ' (1)' : ''}</summary>
        <label htmlFor={`notes-${job.id}`} className="sr-only">Notes for {job.title}</label>
        <textarea id={`notes-${job.id}`} className={clsx(inputClass, 'mt-2 min-h-20')} value={notes} maxLength={5000}
          onChange={(e) => setNotes(e.target.value)} placeholder="Referral, recruiter name, next step…" />
        <Button size="sm" variant="secondary" className="mt-2" loading={update.isPending}
          disabled={notes === (job.notes ?? '')} onClick={() => update.mutate({ status: job.status, notes })}>Save notes</Button>
      </details>
      <div className="mt-3 flex items-center gap-2 border-t border-ink-100 pt-3">
        {job.job_url && (
          <a href={job.job_url} target="_blank" rel="noopener noreferrer" className={buttonClass('ghost', 'sm')}>
            Listing <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" /><span className="sr-only">(opens in a new tab)</span>
          </a>
        )}
        <Button variant="ghost" size="sm" className="ml-auto" onClick={() => onDelete(job)} aria-label={`Remove ${job.title}`}>
          <Trash2 className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
    </Card>
  )
}

export default function Tracker() {
  useDocumentTitle('Tracker')
  const saved = useSavedJobs()
  const queryClient = useQueryClient()
  const [filter, setFilter] = useState<JobStatus | 'all'>('all')
  const [toDelete, setToDelete] = useState<SavedJob | null>(null)
  const remove = useMutation({
    mutationFn: (id: number) => api.deleteJob(id),
    onSuccess: () => {
      setToDelete(null)
      toast.success('Removed from tracker.')
      void queryClient.invalidateQueries({ queryKey: keys.savedJobs })
    },
    onError: (e: ApiError) => toast.error(e.message),
  })

  const jobs = saved.data ?? []
  const visibleStatuses = filter === 'all' ? JOB_STATUSES : [filter]

  return (
    <>
      <PageHeader title="Application tracker" description="Move each saved job through your pipeline and keep notes." />
      {saved.isPending ? (
        <div className="grid gap-4 md:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40" />)}</div>
      ) : saved.isError ? (
        <Alert tone="error" action={<Button size="sm" variant="secondary" onClick={() => void saved.refetch()}>Retry</Button>}>
          {(saved.error as ApiError).message}
        </Alert>
      ) : jobs.length === 0 ? (
        <EmptyState icon={<ListChecks className="h-5 w-5" />} title="Nothing tracked yet"
          action={<Link to="/jobs" className={buttonClass()}>Find jobs</Link>}>
          Save listings from search results to track them here.
        </EmptyState>
      ) : (
        <>
          <div role="group" aria-label="Filter by status" className="mb-6 flex flex-wrap gap-2">
            {(['all', ...JOB_STATUSES] as const).map((s) => {
              const count = s === 'all' ? jobs.length : jobs.filter((j) => j.status === s).length
              return (
                <button key={s} type="button" aria-pressed={filter === s} onClick={() => setFilter(s)}
                  className={clsx('rounded-full border px-3 py-1 text-sm font-medium transition-colors focus-ring',
                    filter === s ? 'border-accent-700 bg-accent-700 text-white' : 'border-ink-300 bg-white text-ink-700 hover:bg-ink-50')}>
                  {s === 'all' ? 'All' : STATUS_LABEL[s]} <span className="tabular-nums">({count})</span>
                </button>
              )
            })}
          </div>
          <div className={clsx('grid gap-6', filter === 'all' && 'xl:grid-cols-5')}>
            {visibleStatuses.map((status) => {
              const column = jobs.filter((j) => j.status === status)
              return (
                <section key={status} aria-labelledby={`col-${status}`}>
                  <h2 id={`col-${status}`} className="mb-3 flex items-center justify-between border-b border-ink-200 pb-2 text-sm font-semibold text-ink-800">
                    {STATUS_LABEL[status]} <span className="tabular-nums text-ink-600">{column.length}</span>
                  </h2>
                  {column.length === 0 ? (
                    <p className="rounded-lg border border-dashed border-ink-300 p-4 text-center text-sm text-ink-600">No jobs</p>
                  ) : (
                    <ul className={clsx('grid gap-3', filter !== 'all' && 'md:grid-cols-2 xl:grid-cols-3')}>
                      {column.map((job) => <li key={job.id}><TrackerCard job={job} onDelete={setToDelete} /></li>)}
                    </ul>
                  )}
                </section>
              )
            })}
          </div>
        </>
      )}
      <Dialog open={toDelete !== null} onClose={() => setToDelete(null)} title="Remove from tracker?" size="sm"
        footer={<>
          <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="danger" loading={remove.isPending} onClick={() => toDelete && remove.mutate(toDelete.id)}>Remove</Button>
        </>}>
        <p className="text-sm text-ink-700"><span className="font-medium">{toDelete?.title}</span> and its notes will be deleted.</p>
      </Dialog>
    </>
  )
}
