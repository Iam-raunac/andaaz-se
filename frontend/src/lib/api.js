import { fetchAuthSession } from 'aws-amplify/auth'
import { config } from './config.js'

async function request(path, { method = 'GET', body, auth = true } = {}) {
  const headers = { 'content-type': 'application/json' }
  if (auth) {
    const session = await fetchAuthSession()
    const token = session.tokens?.idToken?.toString()
    if (!token) throw new Error('Please log in again')
    headers.authorization = `Bearer ${token}`
  }
  const res = await fetch(`${config().apiUrl}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  let data = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) {
    const err = new Error(data?.error || `HTTP ${res.status}`)
    err.status = res.status
    throw err
  }
  return data
}

export const api = {
  listRecipes: () => request('/recipes'),
  createRecipe: (file) => request('/recipes', { method: 'POST', body: { contentType: file.type || 'video/mp4', fileName: file.name, size: file.size } }),
  getRecipe: (id) => request(`/recipes/${id}`),
  deleteRecipe: (id) => request(`/recipes/${id}`, { method: 'DELETE' }),
  getTrace: (id) => request(`/recipes/${id}/trace`),
  editStep: (id, index, edit) => request(`/recipes/${id}/steps/${index}`, { method: 'PATCH', body: edit }),
  approve: (id) => request(`/recipes/${id}/approve`, { method: 'POST', body: {} }),
  speak: (id, step) => request(`/recipes/${id}/speak`, { method: 'POST', body: { step } }),
  share: (id) => request(`/recipes/${id}/share`, { method: 'POST', body: {} }),
  getShared: (token) => request(`/shared/${token}`, { auth: false }),
  speakShared: (token, step) => request(`/shared/${token}/speak`, { method: 'POST', body: { step }, auth: false }),
  rules: () => request('/rules', { auth: false }),
}

// Upload straight to S3 with the presigned POST from the API, with progress.
export function uploadToS3(upload, file, onProgress) {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    Object.entries(upload.fields).forEach(([k, v]) => form.append(k, v))
    form.append('file', file)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', upload.url)
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total)
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error(`S3 upload failed: ${xhr.status}`)))
    xhr.onerror = () => reject(new Error('Network error during upload'))
    xhr.send(form)
  })
}
