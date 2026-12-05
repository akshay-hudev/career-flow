import { useMutation } from '@tanstack/react-query'
import { Check, Copy } from 'lucide-react'
import { useState } from 'react'

import { api } from '../api/endpoints'
import type { ApiError } from '../api/http'
import type { CareerAdvice, JobResult } from '../api/types'
import { Alert, DegradedNotice } from './ui/Alert'
import { Button } from './ui/Button'
import { Dialog } from './ui/Dialog'
import { Badge, SectionTitle, Spinner } from './ui/primitives'
import { ScoreMeter } from './ui/ScoreMeter'

export function AdviceView({ advice }: { advice: CareerAdvice }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    if (!advice.cover_letter_draft) return
    await navigator.clipboard.writeText(advice.cover_letter_draft)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <div className="space-y-6">
      {advice.degraded && <DegradedNotice notice={advice.notice} />}
      <ScoreMeter value={advice.match_score} label="Resume match for this job" />
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <SectionTitle>Skills you have</SectionTitle>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {advice.matched_skills.length ? advice.matched_skills.map((s) => <Badge key={s} tone="success">{s}</Badge>) : <span className="text-sm text-ink-600">None detected</span>}
          </div>
        </div>
        <div>
          <SectionTitle>Skills to add</SectionTitle>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {advice.missing_skills.length ? advice.missing_skills.map((s) => <Badge key={s} tone="warning">{s}</Badge>) : <span className="text-sm text-ink-600">None detected</span>}
          </div>
        </div>
      </div>
      <section>
        <SectionTitle>Resume suggestions</SectionTitle>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-ink-800">{advice.improvement_suggestions.map((s) => <li key={s}>{s}</li>)}</ul>
      </section>
      <section>
        <SectionTitle>Interview tips</SectionTitle>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-ink-800">{advice.interview_tips.map((s) => <li key={s}>{s}</li>)}</ul>
      </section>
      <section>
        <div className="flex items-center justify-between">
          <SectionTitle>Cover letter draft</SectionTitle>
          {advice.cover_letter_draft && (
            <Button variant="ghost" size="sm" onClick={() => void copy()}>
              {copied ? <Check className="h-4 w-4" aria-hidden="true" /> : <Copy className="h-4 w-4" aria-hidden="true" />}
              {copied ? 'Copied' : 'Copy'}
            </Button>
          )}
        </div>
        {advice.cover_letter_draft ? (
          <p className="mt-2 whitespace-pre-wrap rounded-lg bg-ink-50 p-4 text-sm leading-relaxed text-ink-800">{advice.cover_letter_draft}</p>
        ) : (
          <p className="mt-2 text-sm text-ink-600">Not available while the AI model is unavailable. Try again later.</p>
        )}
      </section>
    </div>
  )
}

export function AdviceDialog({ job, resumeId, onClose }: { job: JobResult | null; resumeId: number | null; onClose: () => void }) {
  const advice = useMutation({
    mutationFn: () => api.careerAdvice({
      resume_id: resumeId ?? 0,
      job_title: job?.title ?? '',
      job_description: job?.description ?? job?.title ?? '',
    }),
  })
  const close = () => {
    advice.reset()
    onClose()
  }
  const description = job ? [job.company, job.location].filter(Boolean).join(' · ') : undefined
  return (
    <Dialog open={job !== null} onClose={close} title={job ? `Advice: ${job.title}` : 'Advice'} description={description} size="lg">
      {advice.isPending ? (
        <div className="flex flex-col items-center py-10 text-center" role="status">
          <Spinner className="h-8 w-8 text-accent-700" />
          <p className="mt-3 font-medium text-ink-900">Writing suggestions…</p>
          <p className="mt-1 text-sm text-ink-600">This usually takes 5–20 seconds.</p>
        </div>
      ) : advice.data ? (
        <AdviceView advice={advice.data} />
      ) : (
        <div className="space-y-4">
          {advice.isError && <Alert tone="error">{(advice.error as ApiError).message}</Alert>}
          <p className="text-sm text-ink-700">
            Compares this listing with your selected resume, then asks the AI model for specific resume edits,
            interview tips and a cover-letter draft. Skill matching runs locally and always works.
          </p>
          <Button onClick={() => advice.mutate()}>Get advice</Button>
        </div>
      )}
    </Dialog>
  )
}
