const lakh = (value: number) => `${(value / 100_000).toFixed(1).replace(/\.0$/, '')} LPA`

export function formatSalary(min: number | null, max: number | null): string | null {
  if (min && max) return `₹${lakh(min)} – ${lakh(max)}`
  if (min) return `From ₹${lakh(min)}`
  if (max) return `Up to ₹${lakh(max)}`
  return null
}

export function formatDate(iso: string | null): string | null {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? '' : 's'}`
}
