export function fmtT(t) {
  const s = Math.max(0, Number(t) || 0)
  const m = Math.floor(s / 60)
  return `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`
}

export const SOURCE = {
  spoken: { label: 'Bola gaya', cls: 'bg-pudina/15 text-pudina', help: 'Cook ne yeh matra khud boli' },
  visual: { label: 'Video mein dikha', cls: 'bg-sky-100 text-sky-800', help: 'Frame mein haath/chammach dekh ke rule se andaza' },
  rule: { label: 'Rule se andaza', cls: 'bg-haldi/20 text-haldi-dark', help: '"Thoda sa" jaise shabd ka fixed rule' },
  user: { label: 'Family ne confirm kiya', cls: 'bg-masala/10 text-masala', help: 'Insaan ne check karke likha' },
  none: { label: 'Pata nahi', cls: 'bg-mirchi/10 text-mirchi', help: 'Na bola gaya, na dikha' },
}

export const FLAME = { low: 'Dheemi aanch', medium: 'Medium aanch', high: 'Tez aanch', off: 'Gas band', unknown: null }

export const STATUS_LABEL = {
  UPLOAD_PENDING: 'Upload ho raha hai',
  EXTRACTING: 'Video tod rahe hain',
  ANALYSING: 'Sun rahe hain aur dekh rahe hain',
  WRITING: 'Recipe likh rahe hain',
  REVIEW: 'Aapke review ka intezaar',
  APPROVED: 'Approved',
  FAILED: 'Fail ho gaya',
}

export function parseError(err) {
  if (!err) return null
  try {
    const j = JSON.parse(err)
    return j.errorMessage || err
  } catch {
    return err
  }
}
