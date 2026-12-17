import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Clock } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Card, CardContent, CardHeader, CardTitle, PriorityBadge, Spinner, StatusBadge } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { formatCountdown } from "@/lib/utils";

export function SLAMonitoringPage() {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/analytics/sla-monitoring")
      .then((res) => setItems(res.data.active_sla_tickets || []))
      .finally(() => setLoading(false));
  }, []);

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">SLA Monitoring &amp; Breach Prediction</h1>
        <p className="text-sm text-muted-foreground">
          Live resolution deadlines alongside prediction-time ML SLA breach probability forecasts.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-primary" /> Active Incident SLA Watchlist
          </CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <Spinner />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left text-xs text-muted-foreground">
                    <th className="pb-2">Ticket</th>
                    <th className="pb-2">Title</th>
                    <th className="pb-2">Priority</th>
                    <th className="pb-2">Status</th>
                    <th className="pb-2">SLA Countdown</th>
                    <th className="pb-2">ML Breach Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {items.map((item) => (
                    <tr key={item.id}>
                      <td className="py-3 font-mono text-xs font-semibold">
                        <Link to={`/tickets/${item.id}`} className="text-primary hover:underline">
                          {item.ticket_number}
                        </Link>
                      </td>
                      <td className="py-3 font-medium">{item.title}</td>
                      <td className="py-3"><PriorityBadge priority={item.priority} /></td>
                      <td className="py-3"><StatusBadge status={item.status} /></td>
                      <td className="py-3">
                        <Badge variant={item.is_breached ? "danger" : "success"}>
                          {formatCountdown(item.seconds_remaining)}
                        </Badge>
                      </td>
                      <td className="py-3">
                        <Badge variant={item.sla_breach_predicted ? "danger" : "info"}>
                          {item.sla_breach_predicted && <AlertTriangle className="h-3 w-3" />}
                          {Math.round((item.sla_breach_risk || 0) * 100)}%
                        </Badge>
                      </td>
                    </tr>
                  ))}
                  {items.length === 0 && (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-muted-foreground">
                        All tickets are within SLA or resolved.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </Layout>
  );
}
