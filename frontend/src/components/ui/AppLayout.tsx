import { useEffect, useState } from "react"
import { NavLink, Outlet, useLocation } from "react-router-dom"
import { apiFetch } from "@/lib/api"
import { supabase } from "@/lib/supabase"
import { Button } from "@/components/ui/button"

type Item = { to: string; label: string; emoji: string; roles?: string[] }

const ITEMS: Item[] = [
  { to: "/", label: "Accueil", emoji: "🏠" },
  { to: "/documents", label: "Documents", emoji: "📄" },
  { to: "/search", label: "Recherche", emoji: "🔍" },
  { to: "/assistant", label: "Assistant", emoji: "🤖" },
  { to: "/validations", label: "Validations", emoji: "✅", roles: ["admin", "gestionnaire"] },
  { to: "/users", label: "Utilisateurs", emoji: "👥", roles: ["admin"] },
]

const ROLE_LABEL: Record<string, string> = {
  admin: "Administrateur",
  gestionnaire: "Gestionnaire",
  analyste: "Analyste",
}

export default function AppLayout() {
  const [role, setRole] = useState<string | null>(null)
  const [pending, setPending] = useState(0)
  const location = useLocation()

  useEffect(() => {
    apiFetch<{ role: string }>("/me")
      .then((me) => setRole(me.role))
      .catch(() => setRole(null))
  }, [])

  // Nombre d'actions à valider, remis à jour à chaque changement de page
  useEffect(() => {
    if (role !== "admin" && role !== "gestionnaire") return
    apiFetch<unknown[]>("/actions?status=en_attente")
      .then((actions) => setPending(actions.length))
      .catch(() => {})
  }, [role, location.pathname])

  const visible = ITEMS.filter((i) => !i.roles || (role !== null && i.roles.includes(role)))

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-10 border-b bg-card/90 backdrop-blur">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-1 px-4 py-2.5">
          <span className="mr-4 flex items-center gap-2 text-lg font-bold">
            <span>📑</span>
            <span>
              Doxelis<span className="text-primary">.</span>
            </span>
          </span>
          {visible.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors ${
                  isActive
                    ? "bg-primary/15 font-medium text-primary"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground"
                }`
              }
            >
              <span>{item.emoji}</span>
              {item.label}
              {item.to === "/validations" && pending > 0 && (
                <span className="rounded-full bg-red-500 px-1.5 py-0.5 text-xs font-medium text-white">
                  {pending}
                </span>
              )}
            </NavLink>
          ))}
          <div className="ml-auto flex items-center gap-3">
            {role && (
              <span className="rounded-full border px-2.5 py-1 text-xs text-muted-foreground">
                👤 {ROLE_LABEL[role] ?? role}
              </span>
            )}
            <Button variant="outline" size="sm" onClick={() => void supabase.auth.signOut()}>
              🚪 Déconnexion
            </Button>
          </div>
        </nav>
      </header>
      <Outlet />
    </div>
  )
}