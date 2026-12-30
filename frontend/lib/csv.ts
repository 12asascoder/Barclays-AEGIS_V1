// Quotes every cell, and defuses values a spreadsheet would run as a formula.
const cell = (v: unknown) => {
  const s = String(v ?? '')
  return `"${(/^[=+\-@\t\r]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`
}

export function downloadFile(name: string, text: string | Blob, type = 'text/plain') {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function downloadCsv(name: string, rows: Record<string, unknown>[], columns: string[]) {
  const lines = [columns, ...rows.map((r) => columns.map((c) => r[c]))]
  downloadFile(name, lines.map((l) => l.map(cell).join(',')).join('\n'), 'text/csv')
}
