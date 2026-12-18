import { useState } from "react"
import { apiFetch } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Card, CardContent } from "@/components/ui/card"

type Hit = {
  chunk_id: string
  document_id: string
  document_title: string
  document_type: string
  company_name: string | null
  reference_number: string | null
  section: string | null
  content: string
  score: number
}

const TYPE_LABEL: Record<string, string> = {
  contrat: "📜 Contrat",
  facture: "🧾 Facture",
  bon_commande: "📦 Bon de commande",
  autre: "📎 Autre",
}

export default function SearchPage() {
  const [q, setQ] = useState("")
  const [type, setType] = useState("")
  const [company, setCompany] = useState("")
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (q.trim().length < 2) return
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams({ q: q.trim(), limit: "8" })
      if (type) params.set("document_type", type)
      if (company.trim()) params.set("company", company.trim())
      setHits(await apiFetch<Hit[]>(`/search?${params.toString()}`))
    } catch (err) {
      setError((err as Error).message)
      setHits(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">🔍 Recherche</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Recherche hybride : le sens de la phrase et les mots exacts sont combinés.
        </p>
      </div>

      <form onSubmit={onSubmit} className="space-y-3">
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ex. : quel est le délai d'intervention en cas de panne bloquante ?"
        />
        <div className="flex flex-wrap gap-3">
          <select
            value={type}
            onChange={(e) => setType(e.target.value)}
            className="h-9 rounded-md border bg-background px-3 text-sm"
          >
            <option value="">🗂️ Tous les types</option>
            <option value="contrat">📜 Contrat</option>
            <option value="facture">🧾 Facture</option>
            <option value="bon_commande">📦 Bon de commande</option>
            <option value="autre">📎 Autre</option>
          </select>
          <Input
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder="🏢 Société (ex. NUMERIA)"
            className="w-56"
          />
          <Button type="submit" disabled={loading}>
            {loading ? "⏳ Recherche…" : "🔍 Rechercher"}
          </Button>
        </div>
      </form>

      {error && (
        <p className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
          ⚠️ {error}
        </p>
      )}
      {hits && hits.length === 0 && (
        <p className="text-sm text-muted-foreground">😕 Aucun résultat.</p>
      )}
      {hits && hits.length > 0 && (
        <p className="text-sm text-muted-foreground">{hits.length} passage(s) trouvé(s)</p>
      )}

      <div className="space-y-3">
        {hits?.map((h) => (
          <Card key={h.chunk_id} className="transition-colors hover:border-primary/50">
            <CardContent className="space-y-2 pt-4">
              <div className="flex items-baseline justify-between gap-3">
                <p className="font-medium">
                  {h.document_title}
                  {h.section ? <span className="text-muted-foreground"> · {h.section}</span> : null}
                </p>
                <span className="shrink-0 rounded-full bg-primary/15 px-2 py-0.5 text-xs text-primary">
                  score {h.score.toFixed(4)}
                </span>
              </div>
              <p className="text-xs text-muted-foreground">
                {TYPE_LABEL[h.document_type] ?? h.document_type} · 🏢 {h.company_name ?? "—"} · #{" "}
                {h.reference_number ?? "—"}
              </p>
              <p className="whitespace-pre-line text-sm">
                {h.content.length > 400 ? h.content.slice(0, 400) + "…" : h.content}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  )
}