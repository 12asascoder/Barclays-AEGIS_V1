// The scoring rules of backend/app/services/regulatory_simulation_service.py, for the live demo.
const RULES = [
  { weight: 0.2, min: 2, words: ['customer', 'subject', 'account holder', 'individual', 'entity', 'name'] },
  { weight: 0.25, min: 3, words: ['suspicious', 'unusual', 'red flag', 'indicator', 'pattern', 'activity'] },
  { weight: 0.2, min: 4, words: ['transaction', 'amount', 'date', 'txn_id', 'transfer', 'payment'] },
  { weight: 0.15, min: 2, words: ['timeline', 'period', 'between', 'occurred', 'date', 'when'] },
  { weight: 0.1, min: 3, words: ['evidence', 'documented', 'recorded', 'observed', 'noted', 'reference'] },
  { weight: 0.1, min: 2, words: ['reasonable', 'belief', 'suspicious', 'indicates', 'suggests', 'likely'] },
]

export function review(text: string) {
  const t = text.toLowerCase()
  let score = 0
  let gaps = 0
  for (const { weight, min, words } of RULES) {
    const n = words.reduce((sum, w) => sum + t.split(w).length - 1, 0)
    const s = n >= min * 2 ? 1 : n >= min ? 0.85 : n >= min * 0.7 ? 0.65 : n > 0 ? 0.4 : 0
    score += s * weight
    if (s < 0.7) gaps++
  }
  score = Math.round(score * 1e4) / 1e4
  const grade = [[0.9, 'A+'], [0.85, 'A'], [0.8, 'B+'], [0.75, 'B'], [0.7, 'C+'], [0.65, 'C'], [0.6, 'D']].find(([min]) => score >= (min as number))?.[1] ?? 'F'
  const verdict = score >= 0.85 && !gaps ? 'Ready to file'
    : score >= 0.75 && gaps <= 1 ? 'Needs minor revisions'
    : score >= 0.65 ? 'Needs significant revisions'
    : score >= 0.5 ? 'Needs major rework' : 'Not ready to file'
  return { score, grade: grade as string, verdict }
}
