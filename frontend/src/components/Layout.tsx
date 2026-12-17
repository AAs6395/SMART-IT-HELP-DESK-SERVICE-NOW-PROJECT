import React, { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  Bell,
  BookOpen,
  Bot,
  BrainCircuit,
  Clock,
  FileSearch,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PlusCircle,
  Server,
  ShieldCheck,
  Sun,
  Ticket,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { api } from "@/lib/api";
import { Badge, Button } from "@/components/ui/primitives";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: Array<"employee" | "support" | "admin">;
}

export function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    if (!user) return;
    api
      .get("/notifications")
      .then((res) => setUnreadCount(res.data.unread_count || 0))
      .catch(() => {});
  }, [user]);

  const dashboardRoute =
    user?.role === "admin"
      ? "/admin/dashboard"
      : user?.role === "support"
      ? "/support/dashboard"
      : "/employee/dashboard";

  const navItems: NavItem[] = [
    { to: dashboardRoute, label: "Dashboard", icon: LayoutDashboard },
    { to: "/tickets", label: "Tickets", icon: Ticket },
    { to: "/tickets/new", label: "Create Ticket", icon: PlusCircle },
    { to: "/assistant", label: "AI Assistant", icon: Bot },
    { to: "/knowledge-base", label: "Knowledge Base", icon: BookOpen },
    { to: "/sla-monitoring", label: "SLA Monitoring", icon: Clock },
    { to: "/ml-analytics", label: "ML & RAG Analytics", icon: BrainCircuit, roles: ["support", "admin"] },
    { to: "/integrations/servicenow", label: "ServiceNow Sync", icon: Server, roles: ["support", "admin"] },
    { to: "/admin/users", label: "Users & Teams", icon: Users, roles: ["admin"] },
    { to: "/admin/audit-logs", label: "Audit Logs", icon: FileSearch, roles: ["admin"] },
  ];

  const visibleNav = navItems.filter((item) => !item.roles || (user && item.roles.includes(user.role)));

  return (
    <div className="min-h-screen flex bg-background text-foreground">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 border-r bg-card transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b px-5">
          <Link to={dashboardRoute} className="flex items-center gap-2.5 font-bold text-base">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <span className="block leading-none">ResolveDesk AI</span>
              <span className="text-[11px] font-normal text-muted-foreground">Enterprise ITSM</span>
            </div>
          </Link>
          <button className="lg:hidden" onClick={() => setMobileOpen(false)}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="space-y-1 p-3">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-secondary hover:text-foreground"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="absolute bottom-0 left-0 right-0 border-t p-4 bg-card">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{user?.name}</p>
              <div className="flex items-center gap-1.5 mt-0.5">
                <Badge variant="info" className="capitalize">
                  {user?.role}
                </Badge>
              </div>
            </div>
            <Button
              variant="ghost"
              size="sm"
              aria-label="Logout"
              onClick={() => {
                logout();
                navigate("/login");
              }}
            >
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b bg-card/90 px-4 lg:px-8 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden rounded-lg p-2 hover:bg-secondary"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-muted-foreground">
              <Activity className="h-3.5 w-3.5 text-emerald-500" />
              <span>Multi-Agent AI Triage &amp; Hybrid RAG Active</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={toggleTheme} aria-label="Toggle dark mode">
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </Button>
            <Link to="/tickets" className="relative rounded-lg border p-2 hover:bg-secondary">
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-rose-500 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </Link>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
