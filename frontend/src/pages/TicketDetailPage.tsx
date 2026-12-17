import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Bot, CheckCircle2, Clock, Send, Server, ShieldAlert } from "lucide-react";
import { Layout } from "@/components/Layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  PriorityBadge,
  Select,
  Spinner,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { api, TicketItem } from "@/lib/api";
import { formatCountdown } from "@/lib/utils";

export function TicketDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const [detail, setDetail] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [commentText, setCommentText] = useState("");
  const [newStatus, setNewStatus] = useState("In Progress");
  const [resolutionNotes, setResolutionNotes] = useState("");
  const [rating, setRating] = useState(5);
  const [feedbackMsg, setFeedbackMsg] = useState("");

  const load = () => {
    setLoading(true);
    api
      .get(`/tickets/${id}`)
      .then((res) => {
        setDetail(res.data);
        setNewStatus(res.data.ticket.status);
        setResolutionNotes(res.data.ticket.resolution_notes || "");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [id]);

  const handleComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    await api.post(`/tickets/${id}/comments`, { comment_text: commentText });
    setCommentText("");
    load();
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.patch(`/tickets/${id}/status`, {
      status: newStatus,
      resolution_notes: resolutionNotes || undefined,
    });
    load();
  };

  const handleApproval = async (approvalId: number, decision: "Approved" | "Rejected") => {
    await api.post(`/tickets/${id}/approvals/${approvalId}`, {
      decision,
      reviewer_notes: `${decision} via ticket detail console.`,
    });
    load();
  };

  const syncServiceNow = async () => {
    await api.post("/servicenow/sync", { ticket_id: Number(id), action: "sync" });
    load();
  };

  const submitFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post(`/tickets/${id}/feedback`, {
      ticket_id: Number(id),
      rating,
      was_ai_helpful: true,
      comment: feedbackMsg,
    });
    setFeedbackMsg("");
    alert("Thank you for your feedback!");
  };

  if (loading) {
    return (
      <Layout>
        <Spinner label="Loading incident details..." />
      </Layout>
    );
  }

  const ticket: TicketItem = detail.ticket;
  const canManage = user?.role === "admin" || user?.role === "support";

  return (
    <Layout>
      <div className="flex flex-wrap items-start justify-between gap-4 mb-6">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="font-mono text-sm font-bold text-primary">{ticket.ticket_number}</span>
            <StatusBadge status={ticket.status} />
            <PriorityBadge priority={ticket.priority} />
            {ticket.requires_priority_review && <Badge variant="warning">Human Priority Review</Badge>}
            {ticket.sentiment_label && (
              <Badge variant={ticket.sentiment_label === "Frustrated" ? "danger" : "default"}>
                Sentiment: {ticket.sentiment_label}
              </Badge>
            )}
          </div>
          <h1 className="text-2xl font-bold tracking-tight">{ticket.title}</h1>
          <p className="text-xs text-muted-foreground mt-1">
            Category: {ticket.category_name} · Service: {ticket.affected_service} · Team:{" "}
            {ticket.assigned_team_name || "Unassigned"}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Badge variant={ticket.sla_state === "breached" ? "danger" : "success"}>
            <Clock className="h-3.5 w-3.5" />
            {ticket.status === "Resolved" || ticket.status === "Closed"
              ? `SLA ${ticket.sla_state}`
              : formatCountdown(ticket.sla_seconds_remaining)}
          </Badge>
          {canManage && (
            <Button variant="outline" size="sm" onClick={syncServiceNow}>
              <Server className="h-4 w-4" />{" "}
              {ticket.servicenow_number ? `Synced (${ticket.servicenow_number})` : "Sync ServiceNow"}
            </Button>
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Description</CardTitle>
            </CardHeader>
            <CardContent className="text-sm whitespace-pre-wrap">{ticket.description}</CardContent>
          </Card>

          {ticket.ai_recommended_solution && (
            <Card className="border-primary/40">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-primary">
                  <Bot className="h-5 w-5" /> AI-Recommended Resolution &amp; Citations
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div className="whitespace-pre-wrap leading-relaxed">{ticket.ai_recommended_solution}</div>
                {ticket.ai_citations?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-2 border-t">
                    {ticket.ai_citations.map((cit, i) => (
                      <Badge key={i} variant="info">
                        {cit}
                      </Badge>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {(detail.approvals || []).length > 0 && (
            <Card className="border-amber-500/40">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-amber-600 dark:text-amber-400">
                  <ShieldAlert className="h-5 w-5" /> Human Approval Gates
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {detail.approvals.map((a: any) => (
                  <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm">
                    <div>
                      <div className="flex items-center gap-2">
                        <Badge variant="danger">{a.action_type}</Badge>
                        <Badge variant={a.status === "Approved" ? "success" : a.status === "Pending" ? "warning" : "danger"}>
                          {a.status}
                        </Badge>
                      </div>
                      <p className="mt-1">{a.action_description}</p>
                    </div>
                    {canManage && a.status === "Pending" && (
                      <div className="flex gap-2">
                        <Button size="sm" onClick={() => handleApproval(a.id, "Approved")}>Approve</Button>
                        <Button size="sm" variant="destructive" onClick={() => handleApproval(a.id, "Rejected")}>Reject</Button>
                      </div>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {/* Comments */}
          <Card>
            <CardHeader>
              <CardTitle>Conversation &amp; Updates</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {(detail.comments || []).map((c: any) => (
                <div key={c.id} className="rounded-lg border p-3 text-sm">
                  <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                    <span className="font-semibold text-foreground">{c.author_name} ({c.author_role})</span>
                    <span>{new Date(c.created_at).toLocaleString()}</span>
                  </div>
                  <p>{c.comment_text}</p>
                </div>
              ))}
              <form onSubmit={handleComment} className="space-y-2 pt-2">
                <Textarea
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  placeholder="Write an update or reply..."
                />
                <Button type="submit" size="sm">
                  <Send className="h-3.5 w-3.5" /> Post Comment
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          {canManage && (
            <Card>
              <CardHeader>
                <CardTitle>Update Ticket Status</CardTitle>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleStatusUpdate} className="space-y-3">
                  <Select value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
                    <option>Open</option>
                    <option>Assigned</option>
                    <option>In Progress</option>
                    <option>Pending Approval</option>
                    <option>Resolved</option>
                    <option>Closed</option>
                  </Select>
                  <Textarea
                    value={resolutionNotes}
                    onChange={(e) => setResolutionNotes(e.target.value)}
                    placeholder="Resolution notes (required when Resolving)..."
                  />
                  <Button type="submit" className="w-full" size="sm">
                    <CheckCircle2 className="h-4 w-4" /> Save Status
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>LangGraph Agent Trace</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {(detail.agent_logs || []).length === 0 ? (
                <p className="text-muted-foreground">No agent execution trace recorded for this ticket.</p>
              ) : (
                detail.agent_logs.map((log: any) => (
                  <div key={log.id} className="flex items-center justify-between rounded border p-2">
                    <div>
                      <p className="font-semibold">{log.step_order}. {log.agent_name}</p>
                      <p className="text-muted-foreground">{log.latency_ms} ms</p>
                    </div>
                    <Badge variant={log.requires_human_approval ? "warning" : "success"}>
                      {log.status}
                    </Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>User Feedback</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={submitFeedback} className="space-y-2">
                <Select value={String(rating)} onChange={(e) => setRating(Number(e.target.value))}>
                  <option value="5">5 - Excellent</option>
                  <option value="4">4 - Good</option>
                  <option value="3">3 - Okay</option>
                  <option value="2">2 - Poor</option>
                  <option value="1">1 - Unresolved</option>
                </Select>
                <Textarea
                  value={feedbackMsg}
                  onChange={(e) => setFeedbackMsg(e.target.value)}
                  placeholder="Optional feedback on resolution & AI..."
                />
                <Button type="submit" variant="outline" size="sm" className="w-full">
                  Submit Rating
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </Layout>
  );
}
