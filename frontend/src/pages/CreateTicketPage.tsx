import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, BookOpen, Copy, Sparkles } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select, Textarea } from "@/components/ui/primitives";
import { api } from "@/lib/api";

export function CreateTicketPage() {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [affectedService, setAffectedService] = useState("General IT");
  const [impact, setImpact] = useState("Medium");
  const [urgency, setUrgency] = useState("Medium");
  const [syncSnow, setSyncSnow] = useState(false);

  const [aiPreview, setAiPreview] = useState<any>(null);
  const [duplicates, setDuplicates] = useState<any[]>([]);
  const [kbHits, setKbHits] = useState<any[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (title.trim().length < 5) {
      setKbHits([]);
      setDuplicates([]);
      return;
    }
    const timer = setTimeout(() => {
      api
        .get(`/kb/search?q=${encodeURIComponent(title)}&top_k=2`)
        .then((res) => setKbHits(res.data.results || []))
        .catch(() => {});
      api
        .post("/ml/check-duplicates", { title, description, threshold: 0.45 })
        .then((res) => setDuplicates(res.data.matches || []))
        .catch(() => {});
    }, 450);
    return () => clearTimeout(timer);
  }, [title, description]);

  const runPreview = async () => {
    if (title.length < 3 || description.length < 5) return;
    const [clsRes, prioRes] = await Promise.all([
      api.post("/ml/classify", { title, description, affected_service: affectedService, impact, urgency }),
      api.post("/ml/predict-priority", { title, description, affected_service: affectedService, impact, urgency }),
    ]);
    setAiPreview({ cls: clsRes.data, prio: prioRes.data });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await api.post("/tickets", {
        title,
        description,
        affected_service: affectedService,
        impact,
        urgency,
        run_ai_triage: true,
        sync_servicenow: syncSnow,
      });
      navigate(`/tickets/${res.data.ticket.id}`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not submit ticket");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Create Support Ticket</h1>
        <p className="text-sm text-muted-foreground">
          ResolveDesk AI automatically classifies, detects duplicates, predicts SLA risk, and retrieves KB evidence.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Incident Details</CardTitle>
          </CardHeader>
          <CardContent>
            {error && (
              <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-500">
                {error}
              </div>
            )}
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="text-xs font-medium mb-1 block">Incident Summary / Title</label>
                <Input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., Corporate VPN disconnects every 10 minutes with timeout"
                  required
                  minLength={5}
                />
              </div>
              <div>
                <label className="text-xs font-medium mb-1 block">Detailed Description</label>
                <Textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Describe symptoms, error codes, and affected users (passwords/keys are automatically redacted)..."
                  required
                  minLength={10}
                />
              </div>
              <div className="grid sm:grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-medium mb-1 block">Affected Service</label>
                  <Input value={affectedService} onChange={(e) => setAffectedService(e.target.value)} />
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Impact</label>
                  <Select value={impact} onChange={(e) => setImpact(e.target.value)}>
                    <option>Low</option>
                    <option>Medium</option>
                    <option>High</option>
                    <option>Critical</option>
                  </Select>
                </div>
                <div>
                  <label className="text-xs font-medium mb-1 block">Urgency</label>
                  <Select value={urgency} onChange={(e) => setUrgency(e.target.value)}>
                    <option>Low</option>
                    <option>Medium</option>
                    <option>High</option>
                    <option>Critical</option>
                  </Select>
                </div>
              </div>

              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={syncSnow} onChange={(e) => setSyncSnow(e.target.checked)} />
                <span>Synchronize incident with ServiceNow upon submission</span>
              </label>

              <div className="flex flex-wrap gap-3 pt-2">
                <Button type="button" variant="outline" onClick={runPreview}>
                  <Sparkles className="h-4 w-4" /> Preview ML Triage
                </Button>
                <Button type="submit" disabled={submitting}>
                  {submitting ? "Running 9-Agent Triage..." : "Submit Ticket"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-4">
          {aiPreview && (
            <Card className="border-primary/40">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Sparkles className="h-4 w-4 text-primary" /> Live ML Triage Preview
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <p>
                  <strong>Category:</strong> {aiPreview.cls.predicted_category}{" "}
                  <Badge variant="info">{Math.round(aiPreview.cls.confidence * 100)}%</Badge>
                </p>
                <p>
                  <strong>Priority:</strong> {aiPreview.prio.predicted_priority}{" "}
                  {aiPreview.prio.requires_human_review && <Badge variant="warning">Human Review</Badge>}
                </p>
                <p className="text-xs text-muted-foreground">
                  Sentiment (Advisory): {aiPreview.prio.sentiment_advisory?.label}
                </p>
              </CardContent>
            </Card>
          )}

          {duplicates.length > 0 && (
            <Card className="border-amber-500/40">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm text-amber-600 dark:text-amber-400">
                  <Copy className="h-4 w-4" /> Potential Duplicate Tickets
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {duplicates.map((d) => (
                  <div key={d.ticket_id} className="rounded border p-2">
                    <span className="font-mono font-bold">{d.ticket_number}</span> · {d.title} (
                    {Math.round(d.similarity_score * 100)}% match)
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                <BookOpen className="h-4 w-4 text-primary" /> Instant Knowledge Deflection
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {kbHits.length === 0 ? (
                <p className="text-muted-foreground flex items-center gap-1.5">
                  <AlertCircle className="h-3.5 w-3.5" /> Start typing your issue title to see verified self-service fixes.
                </p>
              ) : (
                kbHits.map((h) => (
                  <div key={h.point_id} className="rounded-lg border p-3">
                    <p className="font-semibold text-sm">{h.title}</p>
                    <p className="text-muted-foreground mt-1 line-clamp-3">{h.chunk_text}</p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </Layout>
  );
}
