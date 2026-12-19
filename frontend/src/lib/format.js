export function fmtT(t) {
  const s = Math.max(0, Number(t) || 0)
  const m = Math.floor(s / 60)
  return `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`
}

export const SOURCE = {
  spoken: { label: 'Said by the cook', cls: 'bg-pudina/15 text-pudina', help: 'The cook said this amount out loud' },
  visual: { label: 'Seen in video', cls: 'bg-sky-100 text-sky-800', help: 'Estimated by a fixed rule from the hand/spoon seen in the frame' },
  rule: { label: 'Rule estimate', cls: 'bg-haldi/20 text-haldi-dark', help: 'Fixed rule for words like "thoda sa" (a little)' },
  user: { label: 'Confirmed by family', cls: 'bg-masala/10 text-masala', help: 'A person checked and wrote this' },
  none: { label: 'Unknown', cls: 'bg-mirchi/10 text-mirchi', help: 'Not said and not seen' },
}

export const FLAME = { low: 'Low flame', medium: 'Medium flame', high: 'High flame', off: 'Gas off', unknown: null }

export const STATUS_LABEL = {
  UPLOAD_PENDING: 'Uploading',
  EXTRACTING: 'Splitting the video',
  ANALYSING: 'Listening and watching',
  WRITING: 'Writing the recipe',
  REVIEW: 'Waiting for your review',
  APPROVED: 'Approved',
  FAILED: 'Failed',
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
