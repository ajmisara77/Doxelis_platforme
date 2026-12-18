import { useState, type FormEvent } from "react"
import { Navigate, useNavigate } from "react-router-dom"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { supabase } from "@/lib/supabase"
import { useSession } from "@/lib/useSession"

export default function LoginPage() {
  const navigate = useNavigate()
  const { session, loading } = useSession()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (!loading && session) return <Navigate to="/" replace />

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    const { error } = await supabase.auth.signInWithPassword({ email, password })
    setSubmitting(false)
    if (error) {
      setError("Email ou mot de passe incorrect.")
    } else {
      navigate("/", { replace: true })
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[radial-gradient(ellipse_at_top,_rgba(76,195,247,0.18),_transparent_60%)] p-4">
      <div className="mb-6 text-center">
        <div className="mb-2 text-5xl">📑🤖</div>
        <h1 className="text-3xl font-bold">
          Doxelis<span className="text-primary">.</span>
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Analyse intelligente de documents d'entreprise
        </p>
      </div>

      <Card className="w-full max-w-sm border-primary/30 shadow-lg shadow-primary/10">
        <CardHeader>
          <CardTitle>🔐 Connexion</CardTitle>
          <CardDescription>Connectez-vous pour accéder à la plateforme.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="email">📧 Email</Label>
              <Input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">🔑 Mot de passe</Label>
              <Input
                id="password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {error && (
              <p className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
                ⚠️ {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting ? "⏳ Connexion..." : "Se connecter →"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}