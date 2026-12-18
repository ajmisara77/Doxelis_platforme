import { useCallback, useEffect, useState } from "react"
import { apiFetch } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"

type Payload = {
  company?: string
  to_email?: string
  subject?: string
  body?: string
  references?: string[]
}
type Action = {
  id: string
  thread_id: string | null
  action_type: string
  status: string
  proposed_payload: Payload
  final_payload: Payload | null
  result: Record<string, unknown> | null
  reviewed_at: string | null
  created_at: string
}

const STATUS_LABEL: Record<string, string> = {
  en_attente: "⏳ En attente",
  approuvee: "👍 Approuvée",
  modifiee: "✏️ Modifiée",
  refusee: "❌ Refusée",
  executee: "✅ Exécutée",
}
const STATUS_STYLE: Record<string, string> = {
  executee: "bg-green-500/20 text-green-300",
  refusee: "bg-red-500/20 text-red-300",
  approuvee: "bg-blue-500/20 text-blue-300",
  modifiee: "bg-blue-500/20 text-blue-300",
}

const formatDate = (iso: string) => new Date(iso).toLocaleString("fr-FR")

function PendingCard({ action, onChanged }: { action: Action; onChanged: () => Promise<void> }) {
  const p = action.proposed_payload
  const [subject, setSubject] = useState(p.subject ?? "")
  const [body, setBody] = useState(p.body ?? "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const edited = subject.trim() !== (p.subject ?? "") || body.trim() !== (p.body ?? "")

  async function send(path: "approve" | "reject", payload: object) {
    setBusy(true)
    setError(null)
    try {
      await apiFetch(`/actions/${action.id}/${path}`, { method: "POST", body: JSON.stringify(payload) })
      await onChanged()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  function reject() {
    const reason = window.prompt("Motif du refus (facultatif) :")
    if (reason === null) return // l'utilisateur a annulé
    void send("reject", { reason: reason.trim() || null })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">✉️ Email proposé par l'agent</CardTitle>
        <p className="text-sm text-muted-foreground">
          À : {p.company} &lt;{p.to_email}&gt; · proposé le {formatDate(action.created_at)}
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="space-y-1">
          <label className="text-sm font-medium">Objet</label>
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={busy} />
        </div>
        <div className="space-y-1">
          <label className="text-sm font-medium">Texte</label>
          <textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
            disabled={busy}
            className="min-h-[220px] w-full rounded-md border bg-background px-3 py-2 text-sm"
          />
        </div>
        {p.references && p.references.length > 0 && (
          <p className="text-xs text-muted-foreground">Documents concernés : {p.references.join(", ")}</p>
        )}
        {error && (
          <p className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
            ⚠️ {error}
          </p>
        )}


        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={busy} onClick={() => void send("approve", { subject, body })}>
            {edited ? "✏️ Approuver avec mes modifications" : "✅ Approuver"}
          </Button>
          <Button variant="outline" disabled={busy} onClick={reject}>
            ❌ Refuser
          </Button>
          <span className="text-xs text-muted-foreground">
            ℹ️ L'envoi est simulé : aucun email réel n'est expédié.
          </span>
        </div>
      </CardContent>
    </Card>
  )
}

function HistoryRow({ action }: { action: Action }) {
  const p = action.final_payload ?? action.proposed_payload
  const reason = action.result?.reason
  return (
    <li className="rounded-md border p-3 text-sm">
      <div className="flex items-start justify-between gap-2">
        <span className="font-medium">{p.subject}</span>
        <span
          className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${STATUS_STYLE[action.status] ?? "bg-slate-100 text-slate-700"}`}
        >
          {STATUS_LABEL[action.status] ?? action.status}
        </span>
      </div>
      <p className="text-xs text-muted-foreground">
        À {p.to_email} · {action.reviewed_at ? formatDate(action.reviewed_at) : formatDate(action.created_at)}
        {action.final_payload ? " · modifié avant envoi" : ""}
        {typeof reason === "string" ? ` · motif : ${reason}` : ""}
      </p>
    </li>
  )
}

export default function ValidationsPage() {
  const [role, setRole] = useState<string | null>(null)
  const [actions, setActions] = useState<Action[]>([])
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setActions(await apiFetch<Action[]>("/actions"))
  }, [])

  useEffect(() => {
    apiFetch<{ role: string }>("/me")
      .then(async (me) => {
        setRole(me.role)
        if (me.role === "admin" || me.role === "gestionnaire") await load()
      })
      .catch((e: Error) => setError(e.message))
  }, [load])

  const canReview = role === "admin" || role === "gestionnaire"
  const pending = actions.filter((a) => a.status === "en_attente")
  const history = actions.filter((a) => a.status !== "en_attente")

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">✅ Validations</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          L'agent propose, c'est toi qui décides : rien n'est exécuté sans ton accord.
        </p>
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      {role && !canReview && (
        <p className="text-sm text-muted-foreground">
          Seuls les administrateurs et les gestionnaires peuvent valider les actions proposées par l'agent.
        </p>
      )}

      {canReview && (
        <>
          <section className="space-y-3">
            <h2 className="text-lg font-medium">⏳ En attente ({pending.length})</h2>
            {pending.length === 0 && (
              <p className="text-sm text-muted-foreground">Aucune action à valider.</p>
            )}
            {pending.map((a) => (
              <PendingCard key={a.id} action={a} onChanged={load} />
            ))}
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-medium">📚 Historique ({history.length})</h2>
            {history.length === 0 && (
              <p className="text-sm text-muted-foreground">Aucune action traitée.</p>
            )}
            <ul className="space-y-2">
              {history.map((a) => (
                <HistoryRow key={a.id} action={a} />
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  )
}