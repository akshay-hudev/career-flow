import { ArrowRight, FileSearch, ListChecks, MessageSquareText, Scale } from 'lucide-react'
import { Link } from 'react-router-dom'

import { buttonClass } from '../components/ui/Button'
import { Badge, Card } from '../components/ui/primitives'
import { ScoreMeter } from '../components/ui/ScoreMeter'
import { Logo } from '../components/layout/Logo'
import { useDocumentTitle } from '../hooks/useDocumentTitle'

const steps = [
  {
    icon: FileSearch,
    title: 'Upload your resume',
    body: 'We read the PDF’s text, detect the technical skills it mentions and check which standard sections it has.',
  },
  {
    icon: Scale,
    title: 'Search and rank',
    body: 'Search live listings from Adzuna. Each result is scored against your resume with TF-IDF cosine similarity, and shows the skills you have and the ones it asks for that you don’t.',
  },
  {
    icon: MessageSquareText,
    title: 'Prepare',
    body: 'Get resume edits, interview tips and a cover-letter draft for one job, then practise with a mock interview that scores your answers.',
  },
  {
    icon: ListChecks,
    title: 'Track applications',
    body: 'Save jobs and move them from saved to applied, interviewing and offer, with notes for each one.',
  },
]

function ExampleResult() {
  return (
    <Card className="w-full max-w-md p-5" aria-label="Example of a ranked job result">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-semibold text-ink-900">Backend Engineer (Python)</p>
          <p className="text-sm text-ink-600">Example company · Bengaluru</p>
        </div>
        <Badge tone="accent">Top match</Badge>
      </div>
      <div className="mt-4">
        <ScoreMeter value={31} label="Resume match" size="sm" />
      </div>
      <div className="mt-4 space-y-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="w-16 text-ink-600">You have</span>
          {['Python', 'FastAPI', 'PostgreSQL', 'Docker'].map((s) => <Badge key={s} tone="success">{s}</Badge>)}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="w-16 text-ink-600">Missing</span>
          {['AWS', 'Redis'].map((s) => <Badge key={s} tone="warning">{s}</Badge>)}
        </div>
      </div>
      <p className="mt-4 border-t border-ink-100 pt-3 text-xs text-ink-600">Illustration of the results view, not real data.</p>
    </Card>
  )
}

export default function Landing() {
  useDocumentTitle('')
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <header className="border-b border-ink-200">
        <div className="mx-auto flex h-16 max-w-content items-center justify-between px-4 sm:px-6">
          <Logo />
          <nav aria-label="Account" className="flex items-center gap-2">
            <Link to="/login" className={buttonClass('ghost', 'sm')}>Sign in</Link>
            <Link to="/signup" className={buttonClass('primary', 'sm')}>Create account</Link>
          </nav>
        </div>
      </header>

      <main id="main" className="flex-1">
        <section className="mx-auto grid max-w-content items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-2 lg:py-24">
          <div>
            <h1 className="text-4xl font-semibold tracking-tight text-ink-900 sm:text-5xl">
              See which jobs your resume actually fits.
            </h1>
            <p className="mt-5 max-w-xl text-lg text-ink-600">
              CareerFlow ranks job listings by how closely they match your resume, shows the skills each one
              asks for that you are missing, and helps you prepare and track every application.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/signup" className={buttonClass('primary', 'lg')}>
                Get started <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link to="/login" className={buttonClass('secondary', 'lg')}>I have an account</Link>
            </div>
            <p className="mt-4 text-sm text-ink-600">Free. You only need a text-based PDF resume.</p>
          </div>
          <div className="flex justify-center lg:justify-end">
            <ExampleResult />
          </div>
        </section>

        <section aria-labelledby="how" className="border-t border-ink-200 bg-ink-50">
          <div className="mx-auto max-w-content px-4 py-16 sm:px-6">
            <h2 id="how" className="text-2xl font-semibold tracking-tight text-ink-900">How it works</h2>
            <ol className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {steps.map(({ icon: Icon, title, body }, i) => (
                <li key={title} className="rounded-xl border border-ink-200 bg-white p-5">
                  <div className="flex items-center gap-3">
                    <span className="rounded-lg bg-accent-50 p-2 text-accent-700" aria-hidden="true"><Icon className="h-5 w-5" /></span>
                    <span className="text-sm font-medium text-ink-600">Step {i + 1}</span>
                  </div>
                  <h3 className="mt-4 font-semibold text-ink-900">{title}</h3>
                  <p className="mt-2 text-sm text-ink-600">{body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section aria-labelledby="scores" className="mx-auto max-w-content px-4 py-16 sm:px-6">
          <h2 id="scores" className="text-2xl font-semibold tracking-tight text-ink-900">What the numbers mean</h2>
          <dl className="mt-6 grid gap-6 md:grid-cols-3">
            <div>
              <dt className="font-semibold text-ink-900">Match score</dt>
              <dd className="mt-1 text-sm text-ink-600">
                Text similarity between your resume and the listing (0–100), recomputed for every search. It
                compares wording, not meaning: use it to compare listings with each other, not as a probability
                of getting hired.
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-ink-900">Skills you have / missing</dt>
              <dd className="mt-1 text-sm text-ink-600">
                Matched against a list of about 60 common technical skills. Skills outside that list are not detected.
              </dd>
            </div>
            <div>
              <dt className="font-semibold text-ink-900">AI suggestions</dt>
              <dd className="mt-1 text-sm text-ink-600">
                Written by Google Gemini. If the model is unavailable you see a clear notice and built-in guidance instead.
              </dd>
            </div>
          </dl>
        </section>
      </main>

      <footer className="border-t border-ink-200">
        <div className="mx-auto flex max-w-content flex-col gap-2 px-4 py-6 text-sm text-ink-600 sm:flex-row sm:justify-between sm:px-6">
          <p>Built by H M Akshay. The API runs on a free plan, so the first request after a quiet period can take up to a minute.</p>
          <a className="rounded underline underline-offset-2 hover:text-ink-900 focus-ring" href="https://github.com/akshay-hudev/career-flow">
            Source on GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}
