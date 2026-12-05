import { http } from './http'
import type {
  CareerAdvice,
  Evaluation,
  JobResult,
  JobSearchParams,
  JobSearchResponse,
  JobStatus,
  QuestionsResponse,
  QuestionType,
  Resume,
  ResumeUpload,
  SavedJob,
  TokenResponse,
  User,
} from './types'

export const api = {
  register: (body: { email: string; name: string; password: string }) =>
    http.post<TokenResponse>('/auth/register', body).then((r) => r.data),
  login: (body: { email: string; password: string }) =>
    http.post<TokenResponse>('/auth/login', body).then((r) => r.data),
  me: () => http.get<User>('/auth/me').then((r) => r.data),

  listResumes: () => http.get<Resume[]>('/resume/list').then((r) => r.data),
  uploadResume: (file: File, onProgress?: (percent: number) => void) => {
    const form = new FormData()
    form.append('file', file)
    return http
      .post<ResumeUpload>('/resume/upload', form, {
        onUploadProgress: (e) => {
          if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100))
        },
      })
      .then((r) => r.data)
  },
  deleteResume: (id: number) => http.delete(`/resume/${id}`).then(() => undefined),

  searchJobs: (params: JobSearchParams) =>
    http.post<JobSearchResponse>('/jobs/search', params).then((r) => r.data),
  saveJob: (job: JobResult, resumeId: number | null) =>
    http
      .post<SavedJob>('/jobs/save', {
        job_external_id: job.external_id,
        title: job.title,
        company: job.company,
        location: job.location,
        description: job.description,
        salary_min: job.salary_min,
        salary_max: job.salary_max,
        job_url: job.job_url,
        match_score: job.match_score,
        resume_id: resumeId,
      })
      .then((r) => r.data),
  savedJobs: () => http.get<SavedJob[]>('/jobs/saved').then((r) => r.data),
  updateJob: (id: number, body: { status: JobStatus; notes?: string | null }) =>
    http.patch<SavedJob>(`/jobs/saved/${id}/status`, body).then((r) => r.data),
  deleteJob: (id: number) => http.delete(`/jobs/saved/${id}`).then(() => undefined),

  careerAdvice: (body: { resume_id: number; job_title: string; job_description: string }) =>
    http.post<CareerAdvice>('/match/advice', body).then((r) => r.data),
  interviewQuestions: (body: {
    resume_id: number
    job_title: string
    job_description: string
    question_type: QuestionType
    count: number
  }) => http.post<QuestionsResponse>('/interview/questions', body).then((r) => r.data),
  evaluateAnswer: (body: {
    question: string
    user_answer: string
    job_title: string
    ideal_answer_framework: string
  }) => http.post<Evaluation>('/interview/evaluate', body).then((r) => r.data),
}
