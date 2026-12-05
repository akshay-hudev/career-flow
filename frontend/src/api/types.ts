// Mirrors the backend's Pydantic schemas (backend/schemas/*.py).

export interface User {
  id: number
  email: string
  name: string
  created_at: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: User
}

export interface ParsedResume {
  skills: string[]
  experience_years: number | null
  education: string[]
  companies: string[]
  summary: string | null
}

export interface Resume {
  id: number
  filename: string
  parsed_data: ParsedResume | null
  completeness_score: number | null
  uploaded_at: string | null
}

export interface ResumeUpload extends Resume {
  degraded: boolean
  notice: string | null
}

export type JobSource = 'adzuna' | 'demo'

export interface JobResult {
  external_id: string
  title: string
  company: string | null
  location: string | null
  description: string | null
  salary_min: number | null
  salary_max: number | null
  job_url: string | null
  posted_at: string | null
  match_score: number | null
  matched_skills: string[]
  missing_skills: string[]
}

export interface JobSearchParams {
  query: string
  location: string
  results?: number
  resume_id?: number | null
}

export interface JobSearchResponse {
  query: string
  location: string
  total: number
  source: JobSource
  cached: boolean
  ranked: boolean
  jobs: JobResult[]
}

export const JOB_STATUSES = ['saved', 'applied', 'interviewing', 'offered', 'rejected'] as const
export type JobStatus = (typeof JOB_STATUSES)[number]

export interface SavedJob {
  id: number
  job_external_id: string
  title: string
  company: string | null
  location: string | null
  job_url: string | null
  salary_min: number | null
  salary_max: number | null
  match_score: number | null
  status: JobStatus
  notes: string | null
  saved_at: string | null
  applied_at: string | null
}

export interface Degradable {
  degraded: boolean
  notice: string | null
}

export interface CareerAdvice extends Degradable {
  match_score: number
  matched_skills: string[]
  missing_skills: string[]
  improvement_suggestions: string[]
  interview_tips: string[]
  cover_letter_draft: string | null
}

export type QuestionType = 'technical' | 'behavioral' | 'situational' | 'hr'

export interface InterviewQuestion {
  question: string
  ideal_answer_framework: string
  difficulty: 'easy' | 'medium' | 'hard'
}

export interface QuestionsResponse extends Degradable {
  questions: InterviewQuestion[]
}

export interface Evaluation extends Degradable {
  score: number | null
  score_out_of: number
  strengths: string[]
  improvements: string[]
  sample_better_answer: string | null
  verdict: string | null
}

export interface ErrorBody {
  error: { code: string; message: string; details: { field: string; issue: string }[] | null }
  request_id: string | null
}
