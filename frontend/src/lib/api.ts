import { supabase } from "@/lib/supabase"

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000"

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token

  const headers = new Headers(init.headers)
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json")
  }
  if (token) headers.set("Authorization", `Bearer ${token}`)

  const res = await fetch(`${API_URL}${path}`, { ...init, headers })
    if (!res.ok) {
    let detail: unknown = null
    try {
      detail = (await res.json()).detail
    } catch {
      /* réponse sans JSON */
    }
    throw new Error(typeof detail === "string" ? detail : `Erreur ${res.status}`)
  }
  return res.json() as Promise<T>
}