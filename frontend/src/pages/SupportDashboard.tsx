import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Clock, ShieldAlert } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, PriorityBadge, Spinner, StatusBadge } from "@/components/ui/primitives";
import { api, TicketItem } from "@/lib/api";

export function SupportDashboard() {
  const [overview, setOverview] = useState<any>(null);
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = () => {
    setLoading(true);
    Promise.all([
      api.get("/analytics/overview"),
      api.get("/tickets?page_size=8"),
      api.get("/agents/approvals?status=Pending"),
    ])
      .then(([ovRes, tkRes, apRes]) => {
        setOverview(ovRes.data);
        setTickets(tkRes.data.items || []);
        setApprovals(apRes.data.items || []);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleApproval = async (ticketId: number, approvalId: number, decision: "Approved" | "Rejected") => {
    await api.post(`/tickets/${ticketId}/approvals/${approvalId}`, {
      decision,
      reviewer_notes: `Reviewed in Support Engineer dashboard (${decision}).`,
    });
    loadData();
  };

  if (loading) {
    return (
      <Layout>
        <Spinner label="Loading support workbench..." />
      </Layout>
    );
  }

  const kpis = overview?.kpis || {};

  return (
    <Layout>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Support Engineer Workbench</h1>
          <p className="text-sm text-muted-foreground">Review AI recommendations, human approval gates, and assigned incidents.</p>
        </div>
        <Link to="/knowledge-base">
          <Button variant="outline">Author KB Article</Button>
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-4 mb-6">
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">Queue Volume</p>
              <p className="text-2xl font-bold">{kpis.total_tickets ?? 0}</p>
            </div>
            <Clock className="h-7 w-7 text-sky-500" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">Critical Open</p>
              <p className="text-2xl font-bold text-rose-500">{kpis.critical_incidents ?? 0}</p>
            </div>
            <AlertTriangle className="h-7 w-7 text-rose-500" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">Pending Approvals</p>
              <p className="text-2xl font-bold text-amber-500">{approvals.length}</p>
            </div>
            <ShieldAlert className="h-7 w-7 text-amber-500" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">SLA Compliance</p>
              <p className="text-2xl font-bold text-emerald-500">{kpis.sla_compliance_pct ?? 100}%</p>
            </div>
            <CheckCircle2 className="h-7 w-7 text-emerald-500" />
          </CardContent>
        </Card>
      </div>

      {approvals.length > 0 && (
        <Card className="mb-6 border-amber-500/40">
          <CardHeader>
            <CardTitle className="text-amber-600 dark:text-amber-400">
              Pending Human Approval Gates ({approvals.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {approvals.map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Link to={`/tickets/${a.ticket_id}`} className="font-mono text-xs font-bold text-primary hover:underline">
                      {a.ticket_number}
                    </Link>
                    <Badge variant="danger">{a.action_type}</Badge>
                    <Badge variant="warning">{a.risk_level} Risk</Badge>
                  </div>
                  <p className="text-sm font-medium mt-1">{a.action_description}</p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" onClick={() => handleApproval(a.ticket_id, a.id, "Approved")}>
                    Approve
                  </Button>
                  <Button size="sm" variant="destructive" onClick={() => handleApproval(a.ticket_id, a.id, "Rejected")}>
                    Reject
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Assigned &amp; Team Tickets</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="pb-2">Ticket</th>
                  <th className="pb-2">Title</th>
                  <th className="pb-2">Sentiment</th>
                  <th className="pb-2">SLA Risk</th>
                  <th className="pb-2">Priority</th>
                  <th className="pb-2">Status</th>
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
                    <td className="py-3">
                      <Badge variant={t.sentiment_label === "Frustrated" ? "danger" : "default"}>
                        {t.sentiment_label || "Neutral"}
                      </Badge>
                    </td>
                    <td className="py-3">
                      {t.sla_breach_risk != null ? `${Math.round(t.sla_breach_risk * 100)}%` : "—"}
                    </td>
                    <td className="py-3"><PriorityBadge priority={t.priority} /></td>
                    <td className="py-3"><StatusBadge status={t.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </Layout>
  );
}
