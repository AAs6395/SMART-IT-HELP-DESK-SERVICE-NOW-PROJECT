import { useEffect, useState } from "react";
import { FileSearch } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Card, CardContent, CardHeader, CardTitle, Input, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";

export function AuditLogsPage() {
  const [logs, setLogs] = useState<any[]>([]);
  const [action, setAction] = useState("");
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api
      .get(`/admin/audit-logs?action=${encodeURIComponent(action)}`)
      .then((res) => setLogs(res.data.items || []))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Security &amp; Compliance Audit Logs</h1>
        <p className="text-sm text-muted-foreground">Immutable record of authentication, RBAC denials, approvals, and ServiceNow syncs.</p>
      </div>

      <Card className="mb-6">
        <CardContent className="p-4">
          <Input
            placeholder="Filter by action (e.g., login, ticket_created, approval, rbac)..."
            value={action}
            onChange={(e) => setAction(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && load()}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileSearch className="h-5 w-5 text-primary" /> Audit Trail ({logs.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <Spinner />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b text-left text-muted-foreground">
                    <th className="pb-2">Timestamp</th>
                    <th className="pb-2">User</th>
                    <th className="pb-2">Action</th>
                    <th className="pb-2">Resource</th>
                    <th className="pb-2">Status</th>
                    <th className="pb-2">IP</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td className="py-2">{new Date(l.created_at).toLocaleString()}</td>
                      <td className="py-2">{l.user_email || "anonymous"}</td>
                      <td className="py-2 font-mono font-semibold">{l.action}</td>
                      <td className="py-2">{l.resource_type} {l.resource_id ? `#${l.resource_id}` : ""}</td>
                      <td className="py-2"><Badge variant={l.status === "success" ? "success" : "danger"}>{l.status}</Badge></td>
                      <td className="py-2 text-muted-foreground">{l.ip_address || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </Layout>
  );
}
