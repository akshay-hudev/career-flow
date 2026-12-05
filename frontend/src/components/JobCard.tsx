import { Bookmark, BookmarkCheck, Building2, ExternalLink, MapPin, Sparkles } from 'lucide-react'

import type { JobResult } from '../api/types'
import { formatDate, formatSalary } from '../lib/format'
import { Button, buttonClass } from './ui/Button'
import { Badge, Card } from './ui/primitives'
import { ScoreMeter } from './ui/ScoreMeter'

function SkillRow({ label, skills, tone }: { label: string; skills: string[]; tone: 'success' | 'warning' }) {
  if (skills.length === 0) return null
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="mr-1 text-xs font-medium text-ink-600">{label}</span>
      {skills.slice(0, 8).map((s) => <Badge key={s} tone={tone}>{s}</Badge>)}
      {skills.length > 8 && <span className="text-xs text-ink-600">+{skills.length - 8} more</span>}
    </div>
  )
}

export function JobCard({ job, rank, saved, saving, onSave, onAdvice }: {
  job: JobResult
  rank: number | null
  saved: boolean
  saving: boolean
  onSave: () => void
  onAdvice: (() => void) | null
}) {
  const salary = formatSalary(job.salary_min, job.salary_max)
  const posted = formatDate(job.posted_at)
  return (
    <Card className="flex h-full flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold leading-snug text-ink-900">{job.title}</h3>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-600">
            {job.company && <span className="inline-flex items-center gap-1"><Building2 className="h-3.5 w-3.5" aria-hidden="true" />{job.company}</span>}
            {job.location && <span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5" aria-hidden="true" />{job.location}</span>}
          </p>
        </div>
        {rank === 1 && <Badge tone="accent">Top match</Badge>}
      </div>

      {job.match_score != null && (
        <div className="mt-4"><ScoreMeter value={job.match_score} label="Resume match" size="sm" /></div>
      )}
      {(job.matched_skills.length > 0 || job.missing_skills.length > 0) && (
        <div className="mt-4 space-y-2">
          <SkillRow label="You have" skills={job.matched_skills} tone="success" />
          <SkillRow label="Missing" skills={job.missing_skills} tone="warning" />
        </div>
      )}
      {job.description && <p className="mt-4 line-clamp-3 text-sm text-ink-700">{job.description}</p>}
      <p className="mt-3 text-xs text-ink-600">{[salary, posted && `Posted ${posted}`].filter(Boolean).join(' · ')}</p>

      <div className="mt-auto flex flex-wrap gap-2 pt-5">
        <Button variant={saved ? 'secondary' : 'primary'} size="sm" onClick={onSave} disabled={saved} loading={saving} aria-pressed={saved}>
          {saved ? <BookmarkCheck className="h-4 w-4" aria-hidden="true" /> : <Bookmark className="h-4 w-4" aria-hidden="true" />}
          {saved ? 'Saved' : 'Save'}
        </Button>
        {onAdvice && (
          <Button variant="secondary" size="sm" onClick={onAdvice}>
            <Sparkles className="h-4 w-4" aria-hidden="true" /> Advice
          </Button>
        )}
        {job.job_url && (
          <a href={job.job_url} target="_blank" rel="noopener noreferrer" className={buttonClass('ghost', 'sm')}>
            View listing <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        )}
      </div>
    </Card>
  )
}
