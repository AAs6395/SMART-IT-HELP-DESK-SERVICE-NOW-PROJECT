import { useEffect, useState } from "react";
import { RefreshCw, Server } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";

export function ServiceNowPage() {
  const [statusData, setStatusData] = useState<any>(null);
  const [groups, setGroups] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    Promise.all([
      api.get("/servicenow/status"),
      api.get("/servicenow/assignment-groups"),
      api.get("/servicenow/logs"),
    ])
      .then(([stRes, grpRes, logRes]) => {
        setStatusData(stRes.data);
        setGroups(grpRes.data.groups || []);
        setLogs(logRes.data.items || []);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return (
      <Layout>
        <Spinner label="Loading ServiceNow integration telemetry..." />
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">ServiceNow Integration Settings</h1>
          <p className="text-sm text-muted-foreground">REST API configuration, category mapping, assignment groups, and sync logs.</p>
        </div>
        <Button variant="outline" onClick={load}>
          <RefreshCw className="h-4 w-4" /> Refresh Groups &amp; Logs
        </Button>
      </div>

      <Card className="mb-6 border-primary/40">
        <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Server className="h-6 w-6 text-primary" />
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold">Integration Mode:</span>
                <Badge variant={statusData?.is_mock_mode ? "warning" : "success"}>
                  {statusData?.is_mock_mode ? "MOCK INTEGRATION MODE" : "LIVE INSTANCE"}
                </Badge>
              </div>
              <p className="text-xs text-muted-foreground mt-1">{statusData?.notice}</p>
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2 mb-6">
        <Card>
          <CardHeader>
            <CardTitle>Local Category &rarr; ServiceNow Mapping</CardTitle>
          </CardHeader>
          <CardContent>
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="pb-2">Local Category</th>
                  <th className="pb-2">SN Category</th>
                  <th className="pb-2">SN Subcategory</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {Object.entries(statusData?.category_mapping || {}).map(([localCat, sn]: [string, any]) => (
                  <tr key={localCat}>
                    <td className="py-2 font-medium">{localCat}</td>
                    <td className="py-2">{sn.category}</td>
                    <td className="py-2 text-muted-foreground">{sn.subcategory}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>ServiceNow Assignment Groups</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {groups.map((g) => (
              <div key={g.sys_id} className="rounded-lg border p-3">
                <p className="font-semibold">{g.name}</p>
                <p className="text-xs text-muted-foreground">{g.description || g.sys_id}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Synchronization Logs</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="pb-2">Time</th>
                  <th className="pb-2">Action</th>
                  <th className="pb-2">Mode</th>
                  <th className="pb-2">SN Number</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">HTTP</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="py-2 font-medium">{l.action}</td>
                    <td className="py-2"><Badge variant="warning">{l.mode}</Badge></td>
                    <td className="py-2 font-mono">{l.servicenow_number || "—"}</td>
                    <td className="py-2"><Badge variant={l.status === "success" ? "success" : "danger"}>{l.status}</Badge></td>
                    <td className="py-2">{l.http_status}</td>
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
