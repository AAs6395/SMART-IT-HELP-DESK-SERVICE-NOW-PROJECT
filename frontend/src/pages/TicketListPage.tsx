import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Button, Card, CardContent, Input, PriorityBadge, Select, Spinner, StatusBadge } from "@/components/ui/primitives";
import { api, TicketItem } from "@/lib/api";

export function TicketListPage() {
  const [items, setItems] = useState<TicketItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priority, setPriority] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const fetchTickets = () => {
    setLoading(true);
    const params = new URLSearchParams({
      page: String(page),
      page_size: "10",
      q,
      status: statusFilter,
      priority,
    });
    api
      .get(`/tickets?${params.toString()}`)
      .then((res) => {
        setItems(res.data.items || []);
        setTotalPages(res.data.total_pages || 1);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchTickets();
  }, [page, statusFilter, priority]);

  return (
    <Layout>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Ticket Management</h1>
          <p className="text-sm text-muted-foreground">Search, filter, and inspect SLA &amp; AI triage status.</p>
        </div>
        <Link to="/tickets/new">
          <Button>New Ticket</Button>
        </Link>
      </div>

      <Card className="mb-6">
        <CardContent className="p-4 grid gap-3 sm:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="h-4 w-4 absolute left-3 top-2.5 text-muted-foreground" />
            <Input
              className="pl-9"
              placeholder="Search ticket ID, title, category..."
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && fetchTickets()}
            />
          </div>
          <Select value={statusFilter} onChange={(e) => { setPage(1); setStatusFilter(e.target.value); }}>
            <option value="">All Statuses</option>
            <option>Open</option>
            <option>Assigned</option>
            <option>In Progress</option>
            <option>Pending Approval</option>
            <option>Resolved</option>
            <option>Closed</option>
          </Select>
          <Select value={priority} onChange={(e) => { setPage(1); setPriority(e.target.value); }}>
            <option value="">All Priorities</option>
            <option>Low</option>
            <option>Medium</option>
            <option>High</option>
            <option>Critical</option>
          </Select>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-4">
          {loading ? (
            <Spinner />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-xs text-muted-foreground">
                      <th className="pb-2">Ticket</th>
                      <th className="pb-2">Title</th>
                      <th className="pb-2">Category</th>
                      <th className="pb-2">Priority</th>
                      <th className="pb-2">Status</th>
                      <th className="pb-2">Assignee</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {items.map((t) => (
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
                        <td className="py-3 text-muted-foreground">{t.assignee_name || t.assigned_team_name || "Unassigned"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between pt-4 mt-4 border-t text-xs">
                <span className="text-muted-foreground">
                  Page {page} of {totalPages}
                </span>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                    Previous
                  </Button>
                  <Button size="sm" variant="outline" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </Layout>
  );
}
