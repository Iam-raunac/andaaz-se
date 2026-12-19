let cached = null

// config.json is written by the CDK stack next to index.html (see infra/andaaz_infra/stack.py).
export async function loadConfig() {
  if (cached) return cached
  const res = await fetch('/config.json', { cache: 'no-store' })
  if (!res.ok) throw new Error(`/config.json: HTTP ${res.status}`)
  cached = await res.json()
  return cached
}

export function config() {
  if (!cached) throw new Error('config not loaded')
  return cached
}
