import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { CareerAdvice, JobResult } from '../../api/types'
import { AdviceView } from '../AdviceDialog'
import { JobCard } from '../JobCard'

const job: JobResult = {
  external_id: 'demo-1',
  title: 'Backend Engineer (Python)',
  company: 'Demo Fintech',
  location: 'Bengaluru',
  description: 'Build payment APIs in Python.',
  salary_min: 1_200_000,
  salary_max: 1_800_000,
  job_url: null,
  posted_at: null,
  match_score: 31.4,
  matched_skills: ['Python', 'FastAPI'],
  missing_skills: ['AWS'],
}

describe('JobCard', () => {
  it('shows the score with an accessible value and the skill gaps', () => {
    render(<JobCard job={job} rank={1} saved={false} saving={false} onSave={() => {}} onAdvice={null} />)
    expect(screen.getByRole('meter', { name: 'Resume match' })).toHaveAttribute('aria-valuenow', '31')
    expect(screen.getByText('Top match')).toBeInTheDocument()
    expect(screen.getByText('Python')).toBeInTheDocument()
    expect(screen.getByText('AWS')).toBeInTheDocument()
    expect(screen.getByText(/₹12 LPA – 18 LPA/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /view listing/i })).not.toBeInTheDocument() // no fake links
  })

  it('calls onSave and reflects the saved state', async () => {
    const onSave = vi.fn()
    const { rerender } = render(<JobCard job={job} rank={null} saved={false} saving={false} onSave={onSave} onAdvice={null} />)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(onSave).toHaveBeenCalledOnce()
    rerender(<JobCard job={job} rank={null} saved saving={false} onSave={onSave} onAdvice={null} />)
    expect(screen.getByRole('button', { name: 'Saved' })).toBeDisabled()
  })
})

describe('AdviceView', () => {
  const base: CareerAdvice = {
    match_score: 28,
    matched_skills: ['Python'],
    missing_skills: ['Kubernetes'],
    improvement_suggestions: ['Mention Kubernetes if you have used it.'],
    interview_tips: ['Prepare a STAR story.'],
    cover_letter_draft: null,
    degraded: true,
    notice: 'The AI model is unavailable right now.',
  }

  it('makes degraded output visibly different and hides the missing cover letter', () => {
    render(<AdviceView advice={base} />)
    expect(screen.getByRole('status')).toHaveTextContent('AI unavailable')
    expect(screen.getByText('The AI model is unavailable right now.')).toBeInTheDocument()
    expect(screen.getByText(/Not available while the AI model is unavailable/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /copy/i })).not.toBeInTheDocument()
  })

  it('shows the cover letter and no notice when the model answered', () => {
    render(<AdviceView advice={{ ...base, degraded: false, notice: null, cover_letter_draft: 'Dear Hiring Manager, ...' }} />)
    expect(screen.queryByText(/AI unavailable/)).not.toBeInTheDocument()
    expect(screen.getByText('Dear Hiring Manager, ...')).toBeInTheDocument()
  })
})
