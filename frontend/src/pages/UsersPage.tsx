import { useCallback, useEffect, useState } from "react"
import { apiFetch } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

type User = {
  id: string
  email: string
  full_name: string | null
  role: string
  is_active: boolean
  created_at: string
  is_me: boolean
}

const ROLE_LABEL: Record<string, string> = {
  admin: "👑 Administrateur",
  gestionnaire: "🧑‍💼 Gestionnaire",
  analyste: "🔎 Analyste",
}

export default function UsersPage() {
  const [role, setRole] = useState<string | null>(null)
  const [users, setUsers] = useState<User[]>([])
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setUsers(await apiFetch<User[]>("/users"))
  }, [])

  useEffect(() => {
    apiFetch<{ role: string }>("/me")
      .then(async (me) => {
        setRole(me.role)
        if (me.role === "admin") await load()
      })
      .catch((e: Error) => setError(e.message))
  }, [load])

  async function update(user: User, changes: { role?: string; is_active?: boolean }) {
    if (changes.is_active === false && !window.confirm(`Désactiver le compte de ${user.email} ?`)) return
    setError(null)
    setBusyId(user.id)
    try {
      await apiFetch(`/users/${user.id}`, { method: "PATCH", body: JSON.stringify(changes) })
      await load()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">👥 Utilisateurs</h1>
        <p className="mt-1 text-sm text-muted-foreground">
            Gère les rôles et l'accès des comptes.
        </p>
      </div>

      {error && (
        <p className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
          ⚠️ {error}
        </p>
      )}

      {role && role !== "admin" && (
        <p className="text-sm text-muted-foreground">
          🔒 Seuls les administrateurs peuvent gérer les utilisateurs.
        </p>
      )}

      {role === "admin" && (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Rôles</CardTitle>
            </CardHeader>
            <CardContent className="space-y-1 text-sm text-muted-foreground">
              <p><b>Analyste</b> : consulte les documents, cherche et interroge l'assistant.</p>
              <p><b>Gestionnaire</b> : en plus, ajoute et supprime des documents et valide les actions de l'agent.</p>
              <p><b>Administrateur</b> : en plus, gère les utilisateurs.</p>
              <p className="pt-1 text-xs">
                Les nouveaux comptes se créent dans Supabase (Authentication → Users) et arrivent en
                analyste.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="overflow-x-auto pt-6">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2">Email</th>
                    <th className="py-2">Nom</th>
                    <th className="py-2">Rôle</th>
                    <th className="py-2">Compte</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id} className="border-b last:border-0">
                      <td className="py-2">
                        {u.email}
                        {u.is_me && <span className="ml-2 text-xs text-muted-foreground">(vous)</span>}
                      </td>
                      <td className="py-2">{u.full_name ?? "—"}</td>
                      <td className="py-2">
                        <select
                          value={u.role}
                          disabled={u.is_me || busyId === u.id}
                          onChange={(e) => void update(u, { role: e.target.value })}
                          className="h-9 rounded-md border bg-background px-2 text-sm disabled:opacity-60"
                        >
                          {Object.entries(ROLE_LABEL).map(([value, label]) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-2">
                        <Button
                          size="sm"
                          variant={u.is_active ? "outline" : "default"}
                          disabled={u.is_me || busyId === u.id}
                          onClick={() => void update(u, { is_active: !u.is_active })}
                        >
                          {u.is_active ? "🚫 Désactiver" : "♻️ Réactiver"}
                        </Button>
                        {!u.is_active && <span className="ml-2 text-xs text-red-400">désactivé</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}