import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { FileText, Trash2, UploadCloud } from 'lucide-react'
import { useState } from 'react'
import { useDropzone, type FileRejection } from 'react-dropzone'
import toast from 'react-hot-toast'
import { Link } from 'react-router-dom'

import { api } from '../api/endpoints'
import type { ApiError } from '../api/http'
import type { Resume } from '../api/types'
import { Alert } from '../components/ui/Alert'
import { Button, buttonClass } from '../components/ui/Button'
import { Dialog } from '../components/ui/Dialog'
import { Badge, Card, EmptyState, PageHeader, SectionTitle, Skeleton, Spinner } from '../components/ui/primitives'
import { ScoreMeter } from '../components/ui/ScoreMeter'
import { keys, useResumes } from '../hooks/queries'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { formatDate } from '../lib/format'

const MAX_BYTES = 5 * 1024 * 1024

function Dropzone({ onFile, busy, progress }: { onFile: (f: File) => void; busy: boolean; progress: number | null }) {
  const [rejection, setRejection] = useState<string | null>(null)
  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: { 'application/pdf': ['.pdf'] },
    maxFiles: 1,
    maxSize: MAX_BYTES,
    disabled: busy,
    onDropAccepted: ([file]) => {
      setRejection(null)
      if (file) onFile(file)
    },
    onDropRejected: (rejections: FileRejection[]) => {
      const code = rejections[0]?.errors[0]?.code
      setRejection(code === 'file-too-large' ? 'That file is larger than 5 MB.' : 'Please choose a single PDF file.')
    },
  })
  return (
    <div>
      <div
        {...getRootProps({
          role: 'button',
          'aria-label': 'Upload a PDF resume: press Enter to choose a file, or drop one here',
          'aria-describedby': 'dropzone-hint',
        })}
        className={clsx(
          'flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors focus-ring',
          isDragActive ? 'border-accent-600 bg-accent-50' : 'border-ink-300 bg-white hover:border-ink-400',
          busy && 'cursor-wait opacity-80',
        )}
      >
        <input {...getInputProps()} />
        {busy ? (
          <>
            <Spinner className="h-8 w-8 text-accent-700" />
            <p className="mt-3 font-medium text-ink-900" role="status">
              {progress !== null && progress < 100 ? `Uploading… ${progress}%` : 'Reading your resume…'}
            </p>
            <p className="mt-1 text-sm text-ink-600">Extracting text and skills; the AI summary can take a few seconds.</p>
          </>
        ) : (
          <>
            <UploadCloud className="h-8 w-8 text-ink-500" aria-hidden="true" />
            <p className="mt-3 font-medium text-ink-900">{isDragActive ? 'Drop the PDF here' : 'Drag a PDF here, or click to choose'}</p>
            <p id="dropzone-hint" className="mt-1 text-sm text-ink-600">Text-based PDF, up to 5 MB. Scanned images can’t be read.</p>
          </>
        )}
      </div>
      {rejection && <p className="mt-2 text-sm font-medium text-red-700" role="alert">{rejection}</p>}
    </div>
  )
}

function ResumeCard({ resume, onDelete }: { resume: Resume; onDelete: (r: Resume) => void }) {
  const parsed = resume.parsed_data
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="rounded-lg bg-accent-50 p-2 text-accent-700" aria-hidden="true"><FileText className="h-5 w-5" /></span>
          <div className="min-w-0">
            <h3 className="truncate font-medium text-ink-900">{resume.filename}</h3>
            <p className="text-sm text-ink-600">Uploaded {formatDate(resume.uploaded_at)}</p>
          </div>
        </div>
        <Button variant="ghost" size="sm" onClick={() => onDelete(resume)} aria-label={`Delete ${resume.filename}`}>
          <Trash2 className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
      {resume.completeness_score != null && (
        <div className="mt-5">
          <ScoreMeter value={resume.completeness_score} label="Section completeness"
            caption="How many standard sections we detected (skills, education, experience, employers, summary). Not an ATS score." />
        </div>
      )}
      {parsed?.summary && <p className="mt-4 text-sm leading-relaxed text-ink-700">{parsed.summary}</p>}
      {parsed && parsed.skills.length > 0 && (
        <div className="mt-4">
          <p className="text-xs font-medium text-ink-600">Skills detected ({parsed.skills.length})</p>
          <div className="mt-2 flex flex-wrap gap-1.5">{parsed.skills.map((s) => <Badge key={s}>{s}</Badge>)}</div>
        </div>
      )}
      {parsed && (parsed.education.length > 0 || parsed.companies.length > 0 || parsed.experience_years) && (
        <details className="group mt-4 text-sm">
          <summary className="cursor-pointer rounded font-medium text-accent-700 focus-ring">More details</summary>
          <dl className="mt-3 space-y-3 text-ink-700">
            {parsed.experience_years != null && (<div><dt className="text-xs font-medium text-ink-600">Experience</dt><dd>{parsed.experience_years} years</dd></div>)}
            {parsed.education.length > 0 && (<div><dt className="text-xs font-medium text-ink-600">Education</dt><dd><ul className="list-disc pl-5">{parsed.education.map((e) => <li key={e}>{e}</li>)}</ul></dd></div>)}
            {parsed.companies.length > 0 && (<div><dt className="text-xs font-medium text-ink-600">Organisations mentioned</dt><dd>{parsed.companies.join(' · ')}</dd></div>)}
          </dl>
        </details>
      )}
      <div className="mt-5 border-t border-ink-100 pt-4">
        <Link to={`/jobs?resume=${resume.id}`} className={buttonClass('secondary', 'sm')}>Rank jobs with this resume</Link>
      </div>
    </Card>
  )
}

export default function Resumes() {
  useDocumentTitle('Resumes')
  const queryClient = useQueryClient()
  const resumes = useResumes()
  const [progress, setProgress] = useState<number | null>(null)
  const [toDelete, setToDelete] = useState<Resume | null>(null)
  const [lastNotice, setLastNotice] = useState<string | null>(null)

  const upload = useMutation({
    mutationFn: (file: File) => api.uploadResume(file, setProgress),
    onSuccess: (res) => {
      setLastNotice(res.degraded ? res.notice : null)
      toast.success('Resume analysed.')
      void queryClient.invalidateQueries({ queryKey: keys.resumes })
    },
    onSettled: () => setProgress(null),
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.deleteResume(id),
    onSuccess: () => {
      toast.success('Resume deleted.')
      setToDelete(null)
      void queryClient.invalidateQueries({ queryKey: keys.resumes })
    },
    onError: (e: ApiError) => toast.error(e.message),
  })

  return (
    <>
      <PageHeader title="Resumes" description="Upload a PDF to extract your skills. Saved jobs keep working if you delete a resume later." />
      <div className="grid gap-8 lg:grid-cols-5">
        <section aria-labelledby="upload-title" className="space-y-4 lg:col-span-2">
          <SectionTitle id="upload-title">Upload</SectionTitle>
          <Dropzone onFile={(f) => upload.mutate(f)} busy={upload.isPending} progress={progress} />
          {upload.isError && <Alert tone="error" title="Upload failed">{(upload.error as ApiError).message}</Alert>}
          {lastNotice && <Alert tone="warning">{lastNotice}</Alert>}
        </section>
        <section aria-labelledby="list-title" className="space-y-4 lg:col-span-3">
          <SectionTitle id="list-title">Your resumes</SectionTitle>
          {resumes.isPending ? (
            <Skeleton className="h-48" />
          ) : resumes.isError ? (
            <Alert tone="error" action={<Button size="sm" variant="secondary" onClick={() => void resumes.refetch()}>Retry</Button>}>
              {(resumes.error as ApiError).message}
            </Alert>
          ) : resumes.data.length === 0 ? (
            <EmptyState icon={<FileText className="h-5 w-5" />} title="No resumes yet">Upload one to get skill extraction and ranked job search.</EmptyState>
          ) : (
            resumes.data.map((r) => <ResumeCard key={r.id} resume={r} onDelete={setToDelete} />)
          )}
        </section>
      </div>
      <Dialog open={toDelete !== null} onClose={() => setToDelete(null)} title="Delete resume?" size="sm"
        footer={<>
          <Button variant="secondary" onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="danger" loading={remove.isPending} onClick={() => toDelete && remove.mutate(toDelete.id)}>Delete</Button>
        </>}>
        <p className="text-sm text-ink-700"><span className="font-medium">{toDelete?.filename}</span> will be removed. Jobs you saved with it stay on your tracker.</p>
      </Dialog>
    </>
  )
}
