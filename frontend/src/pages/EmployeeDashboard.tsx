import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bot, CheckCircle2, Clock, PlusCircle, Ticket } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Button, Card, CardContent, CardHeader, CardTitle, PriorityBadge, Spinner, StatusBadge } from "@/components/ui/primitives";
import { api, TicketItem } from "@/lib/api";

export function EmployeeDashboard() {
  const [data, setData] = useState<any>(null);
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.get("/analytics/overview"), api.get("/tickets?page_size=6")])
      .then(([analyticsRes, ticketsRes]) => {
        setData(analyticsRes.data);
        setTickets(ticketsRes.data.items || []);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <Layout>
        <Spinner label="Loading employee workspace..." />
      </Layout>
    );
  }

  const kpis = data?.kpis || {};

  return (
    <Layout>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Employee Self-Service Portal</h1>
          <p className="text-sm text-muted-foreground">Track your IT requests, explore AI solutions, or chat with ResolveDesk AI.</p>
        </div>
        <div className="flex gap-2">
          <Link to="/assistant">
            <Button variant="outline">
              <Bot className="h-4 w-4" /> Ask AI Assistant
            </Button>
          </Link>
          <Link to="/tickets/new">
            <Button>
              <PlusCircle className="h-4 w-4" /> Create Ticket
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3 mb-6">
        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">My Total Tickets</p>
              <p className="text-2xl font-bold mt-1">{kpis.total_tickets ?? 0}</p>
            </div>
            <Ticket className="h-8 w-8 text-primary/70" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">Open / In Progress</p>
              <p className="text-2xl font-bold mt-1">{kpis.open_tickets ?? 0}</p>
            </div>
            <Clock className="h-8 w-8 text-amber-500/80" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">Resolved</p>
              <p className="text-2xl font-bold mt-1">{kpis.resolved_tickets ?? 0}</p>
            </div>
            <CheckCircle2 className="h-8 w-8 text-emerald-500/80" />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Recent Support Tickets</CardTitle>
          <Link to="/tickets" className="text-xs text-primary font-medium hover:underline">
            View all
          </Link>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="pb-2 font-medium">Ticket</th>
                  <th className="pb-2 font-medium">Title</th>
                  <th className="pb-2 font-medium">Category</th>
                  <th className="pb-2 font-medium">Priority</th>
                  <th className="pb-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {tickets.map((t) => (
                  <tr key={t.id} className="hover:bg-muted/40">
                    <td className="py-3 font-mono text-xs font-semibold">
                      <Link to={`/tickets/${t.id}`} className="text-primary hover:underline">
                        {t.ticket_number}
                      </Link>
                    </td>
                    <td className="py-3 font-medium">{t.title}</td>
                    <td className="py-3 text-muted-foreground">{t.category_name}</td>
                    <td className="py-3"><PriorityBadge priority={t.priority} /></td>
                    <td className="py-3"><StatusBadge status={t.status} /></td>
                  </tr>
                ))}
                {tickets.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-muted-foreground">
                      No tickets submitted yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </Layout>
  );
}
