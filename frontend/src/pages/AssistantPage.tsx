import { useCallback, useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { apiFetch } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"

type Thread = { id: string; title: string; created_at: string; updated_at: string }
type Message = { id: string; role: "user" | "assistant"; content: string; created_at: string }
type ThreadDetail = Thread & { messages: Message[] }

export default function AssistantPage() {
  const [threads, setThreads] = useState<Thread[]>([])
  const [active, setActive] = useState<ThreadDetail | null>(null)
  const [error, setError] = useState<string | null>(null)

  const loadThreads = useCallback(async () => {
    setThreads(await apiFetch<Thread[]>("/threads"))
  }, [])

  useEffect(() => {
    loadThreads().catch((e: Error) => setError(e.message))
  }, [loadThreads])

  async function run(action: () => Promise<void>) {
    setError(null)
    try {
      await action()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const openThread = (id: string) =>
    run(async () => setActive(await apiFetch<ThreadDetail>(`/threads/${id}`)))

  const newThread = () =>
    run(async () => {
      const t = await apiFetch<Thread>("/threads", { method: "POST", body: JSON.stringify({}) })
      await loadThreads()
      setActive(await apiFetch<ThreadDetail>(`/threads/${t.id}`))
    })

  const removeThread = (id: string) =>
    run(async () => {
      if (!window.confirm("Supprimer cette conversation ?")) return
      await apiFetch(`/threads/${id}`, { method: "DELETE" })
      if (active?.id === id) setActive(null)
      await loadThreads()
    })

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Assistant</h1>
        <Link to="/" className="text-sm underline">Retour</Link>
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <div className="grid gap-4 md:grid-cols-[260px_1fr]">
        <aside className="space-y-2">
          <Button className="w-full" onClick={() => void newThread()}>
            Nouvelle conversation
          </Button>
          {threads.length === 0 && (
            <p className="text-sm text-muted-foreground">Aucune conversation.</p>
          )}
          {threads.map((t) => (
            <div
              key={t.id}
              className={`flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm ${
                active?.id === t.id ? "bg-muted" : ""
              }`}
            >
              <button
                className="flex-1 truncate text-left"
                onClick={() => void openThread(t.id)}
              >
                {t.title}
              </button>
              <button
                className="text-muted-foreground hover:text-red-600"
                aria-label="Supprimer la conversation"
                onClick={() => void removeThread(t.id)}
              >
                ✕
              </button>
            </div>
          ))}
        </aside>

        <section className="flex min-h-[420px] flex-col rounded-md border">
          <div className="flex-1 space-y-3 overflow-y-auto p-4">
            {!active && (
              <p className="text-sm text-muted-foreground">
                Choisissez une conversation ou créez-en une nouvelle.
              </p>
            )}
            {active && active.messages.length === 0 && (
              <p className="text-sm text-muted-foreground">Aucun message pour l'instant.</p>
            )}
            {active?.messages.map((m) => (
              <div
                key={m.id}
                className={`max-w-[80%] whitespace-pre-line rounded-lg px-3 py-2 text-sm ${
                  m.role === "user"
                    ? "ml-auto bg-primary text-primary-foreground"
                    : "bg-muted"
                }`}
              >
                {m.content}
              </div>
            ))}
          </div>
          <form className="flex gap-2 border-t p-3" onSubmit={(e) => e.preventDefault()}>
            <Input disabled placeholder="L'envoi de messages sera activé à l'étape 4.4" />
            <Button type="submit" disabled>Envoyer</Button>
          </form>
        </section>
      </div>
    </div>
  )
}