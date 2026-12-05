import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Search, SearchX } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import toast from 'react-hot-toast'
import { Link, useSearchParams } from 'react-router-dom'

import { api } from '../api/endpoints'
import type { ApiError } from '../api/http'
import type { JobResult } from '../api/types'
import { AdviceDialog } from '../components/AdviceDialog'
import { JobCard } from '../components/JobCard'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { SelectField, TextField } from '../components/ui/Field'
import { Badge, Card, EmptyState, PageHeader, Skeleton } from '../components/ui/primitives'
import { keys, useResumes, useSavedJobs } from '../hooks/queries'
import { useDocumentTitle } from '../hooks/useDocumentTitle'

const LOCATIONS = ['India', 'Bengaluru', 'Hyderabad', 'Pune', 'Chennai', 'Mumbai', 'Delhi', 'Gurugram', 'Noida', 'Kolkata']

export default function Jobs() {
  useDocumentTitle('Find jobs')
  const [params, setParams] = useSearchParams()
  const resumes = useResumes()
  const savedJobs = useSavedJobs()
  const queryClient = useQueryClient()

  const submitted = {
    query: params.get('q') ?? '',
    location: params.get('location') ?? 'India',
    resumeId: params.get('resume') ? Number(params.get('resume')) : null,
  }
  const [query, setQuery] = useState(submitted.query)
  const [location, setLocation] = useState(submitted.location)
  const [resumeId, setResumeId] = useState<number | null>(submitted.resumeId)
  const [adviceJob, setAdviceJob] = useState<JobResult | null>(null)

  // Default to the newest resume once resumes load, if none was chosen.
  useEffect(() => {
    if (resumeId === null && !params.get('resume') && resumes.data?.[0]) setResumeId(resumes.data[0].id)
  }, [resumes.data, resumeId, params])

  const search = useQuery({
    queryKey: ['job-search', submitted],
    queryFn: () => api.searchJobs({ query: submitted.query, location: submitted.location, results: 20, resume_id: submitted.resumeId }),
    enabled: submitted.query.trim().length >= 2,
    staleTime: 5 * 60_000,
    retry: false,
  })

  const savedIds = new Set((savedJobs.data ?? []).map((j) => j.job_external_id))
  const save = useMutation({
    mutationFn: (job: JobResult) => api.saveJob(job, submitted.resumeId),
    onSuccess: () => {
      toast.success('Saved to your tracker.')
      void queryClient.invalidateQueries({ queryKey: keys.savedJobs })
    },
    onError: (e: ApiError) => {
      if (e.code === 'already_saved') {
        toast(e.message)
        void queryClient.invalidateQueries({ queryKey: keys.savedJobs })
      } else toast.error(e.message)
    },
  })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    const next = new URLSearchParams({ q: query.trim(), location })
    if (resumeId) next.set('resume', String(resumeId))
    setParams(next)
  }

  const data = search.data
  return (
    <>
      <PageHeader title="Find jobs" description="Search listings and rank them by how closely they match your resume." />

      <Card className="p-5">
        <form onSubmit={onSubmit} className="grid gap-4 md:grid-cols-12 md:items-end" role="search">
          <TextField wrapperClassName="md:col-span-4" label="Role or keywords" placeholder="e.g. Python backend developer"
            value={query} onChange={(e) => setQuery(e.target.value)} required minLength={2} maxLength={100} />
          <SelectField wrapperClassName="md:col-span-3" label="Location" value={location} onChange={(e) => setLocation(e.target.value)}>
            {LOCATIONS.map((c) => <option key={c} value={c}>{c === 'India' ? 'Anywhere in India' : c}</option>)}
          </SelectField>
          <SelectField wrapperClassName="md:col-span-3" label="Rank against" value={resumeId ?? ''}
            onChange={(e) => setResumeId(e.target.value ? Number(e.target.value) : null)}
            hint={resumes.data?.length === 0 ? <Link className="underline" to="/resumes">Upload a resume</Link> : undefined}>
            <option value="">Don’t rank</option>
            {resumes.data?.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}
          </SelectField>
          <Button type="submit" className="md:col-span-2" loading={search.isFetching} disabled={query.trim().length < 2}>
            <Search className="h-4 w-4" aria-hidden="true" /> Search
          </Button>
        </form>
      </Card>

      <section aria-live="polite" aria-busy={search.isFetching} className="mt-8">
        {!submitted.query ? (
          <EmptyState icon={<Search className="h-5 w-5" />} title="Search to see ranked listings">
            Choose a resume above to rank results and see the skills each listing asks for.
          </EmptyState>
        ) : search.isPending ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-64" />)}</div>
        ) : search.isError ? (
          <Alert tone="error" title="Search failed" action={<Button size="sm" variant="secondary" onClick={() => void search.refetch()}>Try again</Button>}>
            {(search.error as ApiError).message}
          </Alert>
        ) : data && data.jobs.length === 0 ? (
          <EmptyState icon={<SearchX className="h-5 w-5" />} title={`No listings for “${data.query}” in ${data.location}`}>
            Try a broader title (for example “developer” instead of a specific framework) or “Anywhere in India”.
          </EmptyState>
        ) : data ? (
          <>
            <div className="mb-4 flex flex-wrap items-center gap-2 text-sm text-ink-700">
              <p><span className="font-semibold text-ink-900">{data.total}</span> listings for “{data.query}”{data.ranked ? ', best match first' : ''}</p>
              {data.source === 'adzuna' ? <Badge tone="info">Live listings via Adzuna</Badge> : <Badge tone="warning">Sample listings</Badge>}
              {data.cached && <Badge>Cached result</Badge>}
            </div>
            {data.source === 'demo' && (
              <Alert tone="warning" className="mb-4" title="Demo mode">
                These are built-in sample listings so the app can be tried without a job-board API key. They are not real openings.
              </Alert>
            )}
            {!data.ranked && (
              <Alert tone="info" className="mb-4">Results are in the provider’s order. Pick a resume under “Rank against” and search again to rank them.</Alert>
            )}
            <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {data.jobs.map((job, i) => (
                <li key={job.external_id}>
                  <JobCard job={job} rank={data.ranked ? i + 1 : null} saved={savedIds.has(job.external_id)}
                    saving={save.isPending && save.variables?.external_id === job.external_id}
                    onSave={() => save.mutate(job)}
                    onAdvice={submitted.resumeId ? () => setAdviceJob(job) : null} />
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </section>

      <AdviceDialog job={adviceJob} resumeId={submitted.resumeId} onClose={() => setAdviceJob(null)} />
    </>
  )
}
