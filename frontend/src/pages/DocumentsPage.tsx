import { useCallback, useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { apiFetch } from "@/lib/api"

type DocStatus = "en_attente" | "en_cours" | "indexe" | "erreur"

type DocumentItem = {
  id: string
  title: string
  document_type: string
  reference_number: string | null
  company_name: string | null
  document_date: string | null
  status: DocStatus
  file_path: string
}

type IngestResult = { id: string; status: DocStatus; chunks: number; error: string | null }

const STATUS_LABEL: Record<DocStatus, string> = {
  en_attente: "En attente",
  en_cours: "En cours",
  indexe: "Indexé",
  erreur: "Erreur",
}

const STATUS_STYLE: Record<DocStatus, string> = {
  en_attente: "bg-slate-100 text-slate-700",
  en_cours: "bg-blue-100 text-blue-700",
  indexe: "bg-green-100 text-green-700",
  erreur: "bg-red-100 text-red-700",
}

const TYPE_LABEL: Record<string, string> = {
  contrat: "Contrat",
  facture: "Facture",
  bon_commande: "Bon de commande",
  autre: "Autre",
}

function formatDate(iso: string | null) {
  return iso ? iso.split("-").reverse().join("/") : "—"
}

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [canManage, setCanManage] = useState(false)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [docType, setDocType] = useState("autre")
  const [busy, setBusy] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const cameraInput = useRef<HTMLInputElement>(null)

  const refresh = useCallback(async () => {
    setDocuments(await apiFetch<DocumentItem[]>("/documents"))
  }, [])

  useEffect(() => {
    apiFetch<{ role: string }>("/me")
      .then((me) => setCanManage(me.role === "admin" || me.role === "gestionnaire"))
      .catch(() => setCanManage(false))
    refresh().catch((e: Error) => setMessage(`Impossible de charger les documents : ${e.message}`))
  }, [refresh])

  async function uploadFiles(files: File[]) {
    if (files.length === 0) return
    setMessage(null)
    let sent = 0
    const failed: string[] = []
    for (const [i, file] of files.entries()) {
      setBusy(`Envoi ${i + 1}/${files.length} : ${file.name}`)
      const form = new FormData()
      form.append("file", file)
      form.append("document_type", docType)
      try {
        await apiFetch("/documents", { method: "POST", body: form })
        sent++
      } catch {
        failed.push(file.name)
      }
    }
    setBusy(null)
    await refresh()
    setMessage(`${sent} fichier(s) enregistré(s)` + (failed.length ? ` · échec : ${failed.join(", ")}` : ""))
  }




  
  async function deleteSelected() {
    const ids = Array.from(selected)
    if (ids.length === 0) return
    const ok = window.confirm(
      `Supprimer définitivement ${ids.length} document(s) ? Cette action est irréversible.`,
    )
    if (!ok) return
    setMessage(null)
    setBusy(`Suppression de ${ids.length} document(s)...`)
    try {
      const res = await apiFetch<{ deleted: number }>("/documents/delete", {
        method: "POST",
        body: JSON.stringify({ document_ids: ids }),
      })
      setMessage(`${res.deleted} document(s) supprimé(s)`)
      setSelected(new Set())
    } catch (e) {
      setMessage(`Échec de la suppression : ${(e as Error).message}`)
    } finally {
      setBusy(null)
      await refresh()
    }
  }






  async function analyzeSelected() {
    const ids = Array.from(selected)
    if (ids.length === 0) return
    setMessage(null)
    setBusy(`Analyse de ${ids.length} document(s)... (les photos peuvent prendre un moment)`)
    try {
      const results = await apiFetch<IngestResult[]>("/documents/ingest", {
        method: "POST",
        body: JSON.stringify({ document_ids: ids }),
      })
      const errors = results.filter((r) => r.status === "erreur").length
      setMessage(`${results.length - errors} document(s) analysé(s)` + (errors ? ` · ${errors} en erreur` : ""))
      setSelected(new Set())
    } catch (e) {
      setMessage(`Échec de l'analyse : ${(e as Error).message}`)
    } finally {
      setBusy(null)
      await refresh()
    }
  }

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const allSelected = documents.length > 0 && selected.size === documents.length

  return (
    <div className="min-h-screen bg-muted/40 p-4">
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold">Documents</h1>
          <Link to="/" className="text-sm underline">
            Retour au tableau de bord
          </Link>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Ajouter des documents</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {canManage ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <label htmlFor="doc-type" className="text-sm">
                    Type :
                  </label>
                  <select
                    id="doc-type"
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                    className="h-9 rounded-md border bg-background px-2 text-sm"
                  >
                    {Object.entries(TYPE_LABEL).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                  <Button disabled={!!busy} onClick={() => fileInput.current?.click()}>
                    Choisir des fichiers
                  </Button>
                  <Button variant="outline" disabled={!!busy} onClick={() => cameraInput.current?.click()}>
                    Prendre une photo
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  PDF, JPEG, PNG ou WebP, 20 Mo max par fichier. Les fichiers sont enregistrés tout de suite ;
                  l'analyse se lance ensuite sur ceux que vous cochez.
                </p>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">
                Votre rôle permet de consulter les documents, pas d'en ajouter.
              </p>
            )}
            <input
              ref={fileInput}
              type="file"
              multiple
              accept="application/pdf,image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files ?? [])
                e.target.value = ""
                void uploadFiles(files)
              }}
            />
            <input
              ref={cameraInput}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files ?? [])
                e.target.value = ""
                void uploadFiles(files)
              }}
            />
            {busy && <p className="text-sm">{busy}</p>}
            {message && <p className="text-sm text-muted-foreground">{message}</p>}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>{documents.length} document(s)</CardTitle>
            {canManage && (
              <div className="flex gap-2">
                <Button disabled={!!busy || selected.size === 0} onClick={() => void analyzeSelected()}>
                  Analyser la sélection ({selected.size})
                </Button>
                <Button
                  variant="outline"
                  disabled={!!busy || selected.size === 0}
                  onClick={() => void deleteSelected()}
                >
                  Supprimer la sélection ({selected.size})
                </Button>
              </div>
            )}
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-muted-foreground">
                  <th className="w-8 py-2">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={() => setSelected(allSelected ? new Set() : new Set(documents.map((d) => d.id)))}
                    />
                  </th>
                  <th className="py-2">Titre</th>
                  <th className="py-2">Type</th>
                  <th className="py-2">Société</th>
                  <th className="py-2">Date</th>
                  <th className="py-2">Statut</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((d) => (
                  <tr key={d.id} className="border-b last:border-0">
                    <td className="py-2">
                      <input type="checkbox" checked={selected.has(d.id)} onChange={() => toggle(d.id)} />
                    </td>
                    <td className="py-2 font-medium">{d.title}</td>
                    <td className="py-2">{TYPE_LABEL[d.document_type] ?? d.document_type}</td>
                    <td className="py-2">{d.company_name ?? "—"}</td>
                    <td className="py-2">{formatDate(d.document_date)}</td>
                    <td className="py-2">
                      <span className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLE[d.status]}`}>
                        {STATUS_LABEL[d.status]}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {documents.length === 0 && (
              <p className="py-6 text-center text-sm text-muted-foreground">Aucun document pour le moment.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}