import { useCallback, useEffect, useRef, useState, type FormEvent } from "react"
import { apiFetch } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import ReactMarkdown from "react-markdown"

type Citation = {
  chunk_id: string
  document_id: string
  document_title: string
  section: string | null
  excerpt: string
}
type Message = {
  id: string
  role: "user" | "assistant"
  content: string
  created_at: string
  citations: Citation[]
  tool_calls: ToolCall[] | null
}
type Thread = { id: string; title: string; created_at: string; updated_at: string }
type ThreadDetail = Thread & { messages: Message[] }
type ToolCall = { tool: string; args: Record<string, unknown> }



const TOOL_LABELS: Record<string, string> = {
  search_documents: "Recherche dans les documents",
  get_customer: "Fiche société",
  get_contract: "Contrat",
  get_invoice: "Facture",
  search_orders: "Commandes",
  search_invoices: "Factures",
  generate_email: "Brouillon d'email",
}

// Retire les marqueurs [S1], [S2][S3]... : les sources sont affichées sous la réponse
function cleanAnswer(text: string) {
  return text.replace(/(\s*\[S\d+(?:\s*,\s*S\d+)*\])+/g, "")
}

function summarizeTools(calls: ToolCall[]) {
  const counts = new Map<string, number>()
  for (const c of calls) counts.set(c.tool, (counts.get(c.tool) ?? 0) + 1)
  return Array.from(counts, ([tool, n]) => ({ tool, n }))
}

export default function AssistantPage() {
  const [threads, setThreads] = useState<Thread[]>([])
  const [active, setActive] = useState<ThreadDetail | null>(null)
  const [input, setInput] = useState("")
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  const loadThreads = useCallback(async () => {
    setThreads(await apiFetch<Thread[]>("/threads"))
  }, [])

  useEffect(() => {
    loadThreads().catch((e: Error) => setError(e.message))
  }, [loadThreads])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [active?.messages.length, sending])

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

  async function send(e: FormEvent) {
    e.preventDefault()
    const text = input.trim()
    if (!active || text.length < 2 || sending) return

    const threadId = active.id
    const pending: Message = {
      id: "pending",
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
      citations: [],
      tool_calls: null,
    }
    setError(null)
    setSending(true)
    setInput("")
    setActive((prev) => (prev ? { ...prev, messages: [...prev.messages, pending] } : prev))

    try {
      const [userMsg, assistantMsg] = await apiFetch<Message[]>(`/threads/${threadId}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: text }),
      })
      setActive((prev) =>
        prev
          ? { ...prev, messages: [...prev.messages.filter((m) => m.id !== "pending"), userMsg, assistantMsg] }
          : prev,
      )
      await loadThreads() // le titre de la conversation vient d'être créé
    } catch (err) {
      setError((err as Error).message)
      setActive((prev) =>
        prev ? { ...prev, messages: prev.messages.filter((m) => m.id !== "pending") } : prev,
      )
      setInput(text) // on rend la question à l'utilisateur
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">🤖 Assistant IA</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Pose tes questions en français : l'assistant cherche dans les documents et cite ses sources.
        </p>
      </div>

      {error && (
        <p className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
          ⚠️ {error}
        </p>
      )}

      <div className="grid gap-4 md:grid-cols-[260px_1fr]">
        <aside className="space-y-2">
          <Button className="w-full" onClick={() => void newThread()}>
            ➕ Nouvelle conversation
          </Button>
          {threads.length === 0 && (
            <p className="animate-pulse text-sm text-muted-foreground">💬 Aucune conversation.</p>
          )}
          {threads.map((t) => (
            <div
              key={t.id}
              className={`flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm ${
                active?.id === t.id ? "border-primary/50 bg-primary/10" : "bg-card"
              }`}
            >
              <button className="flex-1 truncate text-left" onClick={() => void openThread(t.id)}>
                {t.title}
              </button>
              <button
                className="text-muted-foreground hover:text-red-400"
                aria-label="Supprimer la conversation"
                onClick={() => void removeThread(t.id)}
              >
                ✕
              </button>
            </div>
          ))}
        </aside>

        <section className="flex h-[70vh] flex-col rounded-md border bg-card">
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {!active && (
              <p className="text-sm text-muted-foreground">
                👈 Choisissez une conversation ou créez-en une nouvelle.
              </p>
            )}
            {active && active.messages.length === 0 && (
              <p className="text-sm text-muted-foreground">
                💡 Posez une question sur vos contrats, factures ou bons de commande.
              </p>
            )}

            {active?.messages.map((m) => (
              <div key={m.id} className={`max-w-[80%] ${m.role === "user" ? "ml-auto" : ""}`}>
                <div
                  className={`rounded-lg px-3 py-2 text-sm ${
                    m.role === "user"
                      ? "whitespace-pre-line bg-primary text-primary-foreground"
                      : "border bg-secondary"
                  }`}
                >
                  {m.role === "assistant" ? (
                    <div className="space-y-2 [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5">
                      <ReactMarkdown>{cleanAnswer(m.content)}</ReactMarkdown>
                    </div>
                  ) : (
                    m.content
                  )}
                </div>

                {m.tool_calls && m.tool_calls.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {summarizeTools(m.tool_calls).map(({ tool, n }) => (
                      <span
                        key={tool}
                        className="rounded-full border px-2 py-0.5 text-xs text-muted-foreground"
                        title={JSON.stringify(
                          m.tool_calls?.filter((c) => c.tool === tool).map((c) => c.args),
                        )}
                      >
                        🔧 {TOOL_LABELS[tool] ?? tool}
                        {n > 1 ? ` ×${n}` : ""}
                      </span>
                    ))}
                  </div>
                )}

                {m.citations.length > 0 && (
                  <div className="mt-1 space-y-1">
                    {m.citations.map((c) => (
                      <details key={c.chunk_id} className="text-xs text-muted-foreground">
                        <summary className="cursor-pointer">
                          📄 {c.document_title}
                          {c.section ? ` · ${c.section}` : ""}
                        </summary>
                        <p className="mt-1 whitespace-pre-line rounded border p-2">{c.excerpt}</p>
                      </details>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {sending && (
              <p className="text-sm text-muted-foreground">
                🤖 L'assistant consulte les documents…
              </p>
            )}
            <div ref={bottomRef} />
          </div>

          <form className="flex gap-2 border-t p-3" onSubmit={(e) => void send(e)}>
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!active || sending}
              placeholder={active ? "Posez votre question sur les documents…" : "Créez une conversation d'abord"}
            />
            <Button type="submit" disabled={!active || sending || input.trim().length < 2}>
              Envoyer ➤
            </Button>
          </form>
        </section>
      </div>
    </div>
  )
}