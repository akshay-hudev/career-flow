import { useQuery } from '@tanstack/react-query'

import { api } from '../api/endpoints'

export const keys = {
  resumes: ['resumes'] as const,
  savedJobs: ['saved-jobs'] as const,
}

export const useResumes = () => useQuery({ queryKey: keys.resumes, queryFn: api.listResumes })
export const useSavedJobs = () => useQuery({ queryKey: keys.savedJobs, queryFn: api.savedJobs })
