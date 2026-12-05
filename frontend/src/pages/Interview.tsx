import { useMutation } from '@tanstack/react-query'
import clsx from 'clsx'
import { ArrowRight, RotateCcw } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api/endpoints'
import type { ApiError } from '../api/http'
import type { Evaluation, InterviewQuestion, QuestionType } from '../api/types'
import { Alert, DegradedNotice } from '../components/ui/Alert'
import { Button, buttonClass } from '../components/ui/Button'
import { SelectField, TextArea, TextField } from '../components/ui/Field'
import { Badge, Card, EmptyState, PageHeader, SectionTitle, Skeleton } from '../components/ui/primitives'
import { useResumes } from '../hooks/queries'
import { useDocumentTitle } from '../hooks/useDocumentTitle'

const TYPES: { value: QuestionType; label: string; hint: string }[] = [
  { value: 'technical', label: 'Technical', hint: 'Stack, fundamentals, system design' },
  { value: 'behavioral', label: 'Behavioural', hint: 'Past experience, STAR answers' },
  { value: 'situational', label: 'Situational', hint: '“What would you do if…”' },
  { value: 'hr', label: 'HR', hint: 'Motivation and fit' },
]
const MIN_ANSWER = 20

interface Session {
  jobTitle: string
  questions: InterviewQuestion[]
  degraded: boolean
  notice: string | null
}

function EvaluationView({ evaluation }: { evaluation: Evaluation }) {
  return (
    <div className="space-y-4">
      {evaluation.degraded && <DegradedNotice notice={evaluation.notice} />}
      {evaluation.score != null && (
        <p className="text-sm text-ink-700">
          Score <span className="text-2xl font-semibold tabular-nums text-ink-900">{evaluation.score}</span>
          <span className="text-ink-600">/{evaluation.score_out_of}</span>
          {evaluation.verdict && <span className="ml-2">{evaluation.verdict}</span>}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {evaluation.strengths.length > 0 && (
          <div><SectionTitle>Strengths</SectionTitle><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-800">{evaluation.strengths.map((s) => <li key={s}>{s}</li>)}</ul></div>
        )}
        <div><SectionTitle>To improve</SectionTitle><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-800">{evaluation.improvements.map((s) => <li key={s}>{s}</li>)}</ul></div>
      </div>
      {evaluation.sample_better_answer && (
        <div><SectionTitle>A stronger answer</SectionTitle><p className="mt-2 rounded-lg bg-ink-50 p-4 text-sm leading-relaxed text-ink-800">{evaluation.sample_better_answer}</p></div>
      )}
    </div>
  )
}

export default function Interview() {
  useDocumentTitle('Mock interview')
  const resumes = useResumes()
  const [resumeId, setResumeId] = useState<number | ''>('')
  const [jobTitle, setJobTitle] = useState('')
  const [jobDescription, setJobDescription] = useState('')
  const [questionType, setQuestionType] = useState<QuestionType>('technical')
  const [count, setCount] = useState(5)
  const [session, setSession] = useState<Session | null>(null)
  const [index, setIndex] = useState(0)
  const [answer, setAnswer] = useState('')
  const [evaluations, setEvaluations] = useState<Record<number, Evaluation>>({})
  const [finished, setFinished] = useState(false)

  const effectiveResume = resumeId === '' ? resumes.data?.[0]?.id ?? null : resumeId
  const start = useMutation({
    mutationFn: () => api.interviewQuestions({ resume_id: effectiveResume ?? 0, job_title: jobTitle.trim(), job_description: jobDescription, question_type: questionType, count }),
    onSuccess: (res) => {
      setSession({ jobTitle: jobTitle.trim(), questions: res.questions, degraded: res.degraded, notice: res.notice })
      setIndex(0); setAnswer(''); setEvaluations({}); setFinished(false)
    },
  })
  const current = session?.questions[index]
  const evaluate = useMutation({
    mutationFn: () => api.evaluateAnswer({ question: current?.question ?? '', user_answer: answer, job_title: session?.jobTitle ?? '', ideal_answer_framework: current?.ideal_answer_framework ?? '' }),
    onSuccess: (res) => setEvaluations((prev) => ({ ...prev, [index]: res })),
  })

  function next() {
    evaluate.reset()
    setAnswer('')
    if (session && index < session.questions.length - 1) setIndex(index + 1)
    else setFinished(true)
  }

  if (resumes.isPending) return <Skeleton className="h-64" />
  if (resumes.data?.length === 0) {
    return (
      <>
        <PageHeader title="Mock interview" />
        <EmptyState icon={<ArrowRight className="h-5 w-5" />} title="Upload a resume first"
          action={<Link to="/resumes" className={buttonClass()}>Upload resume</Link>}>
          Questions are tailored to the skills on your resume.
        </EmptyState>
      </>
    )
  }

  if (!session) {
    return (
      <>
        <PageHeader title="Mock interview" description="Practise answering questions for a role and get feedback on each answer." />
        <Card className="max-w-2xl p-6">
          <form className="space-y-5" onSubmit={(e: FormEvent) => { e.preventDefault(); start.mutate() }}>
            {start.isError && <Alert tone="error">{(start.error as ApiError).message}</Alert>}
            <SelectField label="Resume" value={effectiveResume ?? ''} onChange={(e) => setResumeId(Number(e.target.value))}>
              {resumes.data?.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}
            </SelectField>
            <TextField label="Target role" placeholder="e.g. Backend Engineer" required minLength={1} maxLength={255}
              value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} />
            <TextArea label="Job description (optional)" hint="Paste the listing for more specific questions."
              value={jobDescription} onChange={(e) => setJobDescription(e.target.value)} maxLength={20000} />
            <fieldset>
              <legend className="mb-2 text-sm font-medium text-ink-800">Question type</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {TYPES.map((t) => (
                  <label key={t.value} htmlFor={`qt-${t.value}`} className={clsx('flex cursor-pointer gap-3 rounded-lg border p-3 focus-within:ring-2 focus-within:ring-accent-600',
                    questionType === t.value ? 'border-accent-700 bg-accent-50' : 'border-ink-300 bg-white hover:bg-ink-50')}>
                    <input id={`qt-${t.value}`} type="radio" name="question-type" value={t.value} checked={questionType === t.value}
                      onChange={() => setQuestionType(t.value)} className="mt-1 accent-accent-700" />
                    <span><span className="block text-sm font-medium text-ink-900">{t.label}</span><span className="block text-xs text-ink-600">{t.hint}</span></span>
                  </label>
                ))}
              </div>
            </fieldset>
            <SelectField label="Number of questions" value={count} onChange={(e) => setCount(Number(e.target.value))} wrapperClassName="max-w-40">
              {[3, 5, 8].map((n) => <option key={n} value={n}>{n}</option>)}
            </SelectField>
            <Button type="submit" loading={start.isPending} disabled={!jobTitle.trim() || effectiveResume === null}>Start interview</Button>
          </form>
        </Card>
      </>
    )
  }

  const scored = Object.values(evaluations).filter((e) => e.score != null)
  const average = scored.length ? scored.reduce((sum, e) => sum + (e.score ?? 0), 0) / scored.length : null

  if (finished) {
    return (
      <>
        <PageHeader title="Interview summary" description={session.jobTitle}
          actions={<Button variant="secondary" onClick={() => setSession(null)}><RotateCcw className="h-4 w-4" aria-hidden="true" /> New session</Button>} />
        <Card className="mb-6 p-6">
          <p className="text-sm text-ink-700">
            {average != null
              ? <>Average score <span className="text-3xl font-semibold tabular-nums text-ink-900">{average.toFixed(1)}</span>/10 across {scored.length} scored answer{scored.length === 1 ? '' : 's'}.</>
              : 'No answers were scored in this session.'}
          </p>
          {scored.length < Object.keys(evaluations).length && <p className="mt-1 text-xs text-ink-600">Answers that could not be scored are excluded from the average.</p>}
        </Card>
        <ol className="space-y-4">
          {session.questions.map((q, i) => (
            <li key={q.question}><Card className="p-5">
              <p className="font-medium text-ink-900">{i + 1}. {q.question}</p>
              <div className="mt-3">{evaluations[i] ? <EvaluationView evaluation={evaluations[i]} /> : <p className="text-sm text-ink-600">Skipped</p>}</div>
            </Card></li>
          ))}
        </ol>
      </>
    )
  }

  const evaluation = evaluations[index]
  return (
    <>
      <PageHeader title={`Question ${index + 1} of ${session.questions.length}`} description={session.jobTitle}
        actions={<Button variant="ghost" onClick={() => setFinished(true)}>End session</Button>} />
      <div className="mb-6 h-1.5 overflow-hidden rounded-full bg-ink-100" role="progressbar" aria-label="Interview progress"
        aria-valuemin={0} aria-valuemax={session.questions.length} aria-valuenow={index + 1}>
        <div className="h-full bg-accent-600" style={{ width: `${((index + 1) / session.questions.length) * 100}%` }} />
      </div>
      {session.degraded && <div className="mb-4"><DegradedNotice notice={session.notice} /></div>}
      <Card className="p-6">
        <div className="flex gap-2"><Badge>{current?.difficulty}</Badge><Badge tone="accent">{TYPES.find((t) => t.value === questionType)?.label}</Badge></div>
        <p className="mt-3 text-lg font-medium leading-relaxed text-ink-900">{current?.question}</p>
        {!evaluation ? (
          <form className="mt-5 space-y-3" onSubmit={(e: FormEvent) => { e.preventDefault(); evaluate.mutate() }}>
            {evaluate.isError && <Alert tone="error">{(evaluate.error as ApiError).message}</Alert>}
            <TextArea label="Your answer" className="min-h-40" value={answer} onChange={(e) => setAnswer(e.target.value)} maxLength={8000}
              hint={`${answer.trim().length} characters${answer.trim().length < MIN_ANSWER ? ` (at least ${MIN_ANSWER})` : ''}`} />
            <div className="flex flex-wrap gap-2">
              <Button type="submit" loading={evaluate.isPending} disabled={answer.trim().length < MIN_ANSWER}>Submit answer</Button>
              <Button variant="ghost" onClick={next}>Skip</Button>
            </div>
          </form>
        ) : (
          <div className="mt-5 space-y-5" aria-live="polite">
            <EvaluationView evaluation={evaluation} />
            <Button onClick={next}>{index < session.questions.length - 1 ? 'Next question' : 'See summary'} <ArrowRight className="h-4 w-4" aria-hidden="true" /></Button>
          </div>
        )}
      </Card>
    </>
  )
}
