import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { apiFetch } from "@/lib/api"
import { supabase } from "@/lib/supabase"
import { Link } from "react-router-dom"

type Me = { id: string; email: string; role: string; is_active: boolean }

export default function DashboardPage() {
  const [me, setMe] = useState<Me | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<Me>("/me")
      .then(setMe)
      .catch((e: Error) => setError(e.message))
  }, [])

  return (
    <div className="flex min-h-screen items-center justify-center bg-muted/40 p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Tableau de bord</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {error && <p className="text-red-600">Impossible de joindre le backend : {error}</p>}
          {me && (
            <div className="space-y-1">
              <p>Email : <strong>{me.email}</strong></p>
              <p>Rôle : <strong>{me.role}</strong></p>
              <p>Compte actif : <strong>{me.is_active ? "oui" : "non"}</strong></p>
            </div>
          )}
          {!me && !error && <p>Chargement...</p>}
          <Button variant="outline" onClick={() => supabase.auth.signOut()}>
            Se déconnecter
          </Button>
          <Link to="/documents" className="block text-sm font-medium underline">
            Voir les documents
          </Link>
          <Link to="/search" className="underline">Recherche</Link>
          <Link to="/assistant" className="underline">Assistant</Link>
          <Link to="/validations" className="underline">Validations</Link>
          <Link to="/users" className="underline">Utilisateurs</Link>
        </CardContent>
      </Card>
    </div>
  )
}