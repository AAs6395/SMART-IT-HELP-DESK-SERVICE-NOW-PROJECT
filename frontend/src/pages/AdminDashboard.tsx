import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertOctagon, BrainCircuit, CheckCircle2, Clock, Star, Ticket } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Card, CardContent, CardHeader, CardTitle, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";

const COLORS = ["#10b981", "#3b82f6", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899"];

export function AdminDashboard() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/analytics/overview")
      .then((res) => setData(res.data))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <Layout>
        <Spinner label="Loading executive analytics..." />
      </Layout>
    );
  }

  const kpis = data?.kpis || {};
  const dist = data?.distributions || {};
  const ml = data?.ml_summary || {};

  const kpiCards = [
    { label: "Total Tickets", value: kpis.total_tickets ?? 0, icon: Ticket },
    { label: "Open Incidents", value: kpis.open_tickets ?? 0, icon: Clock },
    { label: "Resolved Tickets", value: kpis.resolved_tickets ?? 0, icon: CheckCircle2 },
    { label: "Critical Open", value: kpis.critical_incidents ?? 0, icon: AlertOctagon },
    { label: "Avg Resolution (hrs)", value: kpis.avg_resolution_hours ?? 0, icon: Clock },
    { label: "SLA Compliance", value: `${kpis.sla_compliance_pct ?? 100}%`, icon: CheckCircle2 },
    { label: "Predicted Breaches", value: kpis.predicted_sla_breaches ?? 0, icon: AlertOctagon },
    { label: "User Satisfaction", value: `${kpis.avg_satisfaction_rating ?? 0}/5`, icon: Star },
  ];

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Executive ITSM &amp; AI Operations Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Live database KPIs, SLA risk predictions, team throughput, and ML model performance.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 mb-6">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.label}>
              <CardContent className="p-4 flex items-center justify-between">
                <div>
                  <p className="text-xs text-muted-foreground">{c.label}</p>
                  <p className="text-2xl font-bold mt-1">{c.value}</p>
                </div>
                <Icon className="h-6 w-6 text-primary/80" />
              </CardContent>
            </Card>
          );
        })}
      </div>

      {ml.best_classifier && (
        <Card className="mb-6 border-primary/30 bg-primary/5">
          <CardContent className="p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <BrainCircuit className="h-6 w-6 text-primary" />
              <div>
                <p className="text-sm font-semibold">Active Production ML Stack: {ml.best_classifier}</p>
                <p className="text-xs text-muted-foreground">
                  Measured Test Accuracy: {(ml.classifier_accuracy * 100).toFixed(1)}% · Macro F1:{" "}
                  {(ml.classifier_macro_f1 * 100).toFixed(1)}% · Priority Accuracy:{" "}
                  {((ml.priority_accuracy || 0) * 100).toFixed(1)}% · SLA ROC-AUC: {ml.sla_roc_auc}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2 mb-6">
        <Card>
          <CardHeader>
            <CardTitle>Tickets by Category</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dist.by_category || []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={60} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Priority Distribution</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={dist.by_priority || []} dataKey="count" nameKey="name" outerRadius={95} label>
                  {(dist.by_priority || []).map((_: any, idx: number) => (
                    <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Support Team Performance &amp; Workload</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="pb-2">Support Team</th>
                  <th className="pb-2">Total Assigned</th>
                  <th className="pb-2">Open</th>
                  <th className="pb-2">Resolved</th>
                  <th className="pb-2">Capacity</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {(data?.team_performance || []).map((team: any) => (
                  <tr key={team.team_id}>
                    <td className="py-2.5 font-medium">{team.team_name}</td>
                    <td className="py-2.5">{team.total}</td>
                    <td className="py-2.5">{team.open}</td>
                    <td className="py-2.5 text-emerald-600 dark:text-emerald-400">{team.resolved}</td>
                    <td className="py-2.5">{team.open} / {team.capacity}</td>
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
