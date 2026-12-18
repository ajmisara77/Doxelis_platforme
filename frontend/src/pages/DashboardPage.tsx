import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { apiFetch } from "@/lib/api"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

type Me = { role: string; full_name?: string | null; email?: string }

type Tile = { to: string; emoji: string; title: string; text: string; roles?: string[] }

const TILES: Tile[] = [
  {
    to: "/assistant",
    emoji: "🤖",
    title: "Assistant IA",
    text: "Pose une question en français : l'assistant cherche dans les documents, utilise les données métier et cite ses sources.",
  },
  {
    to: "/search",
    emoji: "🔍",
    title: "Recherche",
    text: "Recherche hybride (sens + mots-clés) dans les contrats, factures et bons de commande.",
  },
  {
    to: "/documents",
    emoji: "📄",
    title: "Documents",
    text: "Importe tes PDF et suis leur traitement : extraction, découpage, indexation.",
  },
  {
    to: "/validations",
    emoji: "✅",
    title: "Validations",
    text: "Relis, modifie, approuve ou refuse les actions proposées par l'agent.",
    roles: ["admin", "gestionnaire"],
  },
  {
    to: "/users",
    emoji: "👥",
    title: "Utilisateurs",
    text: "Gère les rôles et active ou désactive les comptes.",
    roles: ["admin"],
  },
]

export default function DashboardPage() {
  const [me, setMe] = useState<Me | null>(null)

  useEffect(() => {
    apiFetch<Me>("/me")
      .then(setMe)
      .catch(() => setMe(null))
  }, [])

  const tiles = TILES.filter((t) => !t.roles || (me !== null && t.roles.includes(me.role)))
  const name = me?.full_name || me?.email?.split("@")[0] || ""

  return (
    <main className="mx-auto max-w-5xl p-6">
      <section className="mb-8 rounded-xl border bg-card p-6">
        <h1 className="text-2xl font-bold">
          👋 Bienvenue{name ? `, ${name}` : ""}
        </h1>
        <p className="mt-2 text-muted-foreground">
          Doxelis analyse tes documents d'entreprise (contrats, factures, bons de commande) avec
          une IA qui <span className="text-primary">cite toujours ses sources</span> et qui demande
          ta validation avant toute action.
        </p>
      </section>

      <div className="grid gap-4 sm:grid-cols-2">
        {tiles.map((t) => (
          <Link key={t.to} to={t.to} className="group">
            <Card className="h-full transition-colors group-hover:border-primary">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <span className="text-xl">{t.emoji}</span>
                  {t.title}
                </CardTitle>
                <CardDescription>{t.text}</CardDescription>
              </CardHeader>
              <CardContent>
                <span className="text-sm text-primary">Ouvrir →</span>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>
    </main>
  )
}