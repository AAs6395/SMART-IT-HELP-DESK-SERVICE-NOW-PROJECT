import React, { useEffect, useState } from "react";
import { BookOpen, Plus, Search, ThumbsUp } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select, Spinner, Textarea } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";

export function KnowledgeBasePage() {
  const { user } = useAuth();
  const [articles, setArticles] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [docType, setDocType] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    title: "",
    category_name: "Network issues",
    doc_type: "troubleshooting_guide",
    keywords: "",
    content: "",
    source_reference: "Internal IT KB",
  });

  const load = () => {
    setLoading(true);
    const params = new URLSearchParams({ q, doc_type: docType });
    api
      .get(`/kb/articles?${params.toString()}`)
      .then((res) => setArticles(res.data.items || []))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [docType]);

  const handleUpvote = async (id: number) => {
    await api.post(`/kb/articles/${id}/helpful`);
    load();
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post("/kb/articles", form);
    setShowCreate(false);
    setForm({ ...form, title: "", keywords: "", content: "" });
    load();
  };

  const canAuthor = user?.role === "admin" || user?.role === "support";

  return (
    <Layout>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Enterprise RAG Knowledge Base</h1>
          <p className="text-sm text-muted-foreground">SOPs, incident resolutions, policies, FAQs, and technical docs.</p>
        </div>
        {canAuthor && (
          <Button onClick={() => setShowCreate((v) => !v)}>
            <Plus className="h-4 w-4" /> Add KB Article
          </Button>
        )}
      </div>

      {showCreate && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>Publish &amp; Vector-Index New Article</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="space-y-3">
              <Input
                placeholder="Article title"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
              <div className="grid sm:grid-cols-3 gap-3">
                <Input
                  placeholder="Category"
                  value={form.category_name}
                  onChange={(e) => setForm({ ...form, category_name: e.target.value })}
                />
                <Select value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}>
                  <option value="troubleshooting_guide">Troubleshooting Guide</option>
                  <option value="incident_resolution">Incident Resolution</option>
                  <option value="sop">SOP</option>
                  <option value="it_policy">IT Policy</option>
                  <option value="technical_doc">Technical Doc</option>
                  <option value="faq">FAQ</option>
                </Select>
                <Input
                  placeholder="Keywords (comma separated)"
                  value={form.keywords}
                  onChange={(e) => setForm({ ...form, keywords: e.target.value })}
                />
              </div>
              <Textarea
                placeholder="Step-by-step resolution or policy text..."
                value={form.content}
                onChange={(e) => setForm({ ...form, content: e.target.value })}
                required
                minLength={20}
              />
              <Button type="submit">Publish &amp; Index in Qdrant</Button>
            </form>
          </CardContent>
        </Card>
      )}

      <Card className="mb-6">
        <CardContent className="p-4 grid gap-3 sm:grid-cols-3">
          <div className="relative sm:col-span-2">
            <Search className="h-4 w-4 absolute left-3 top-2.5 text-muted-foreground" />
            <Input
              className="pl-9"
              placeholder="Search knowledge base..."
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
            />
          </div>
          <Select value={docType} onChange={(e) => setDocType(e.target.value)}>
            <option value="">All Document Types</option>
            <option value="troubleshooting_guide">Troubleshooting Guides</option>
            <option value="incident_resolution">Incident Resolutions</option>
            <option value="sop">SOPs</option>
            <option value="it_policy">IT Policies</option>
            <option value="technical_doc">Technical Docs</option>
            <option value="faq">FAQs</option>
          </Select>
        </CardContent>
      </Card>

      {loading ? (
        <Spinner />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {articles.map((a) => (
            <Card key={a.id}>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="info">{a.doc_type}</Badge>
                  <span className="text-xs text-muted-foreground">{a.source_reference}</span>
                </div>
                <CardTitle className="flex items-center gap-2 pt-2">
                  <BookOpen className="h-4 w-4 text-primary shrink-0" />
                  <span>{a.title}</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <p className="text-muted-foreground">{a.content}</p>
                <div className="flex items-center justify-between pt-2 border-t text-xs">
                  <Badge>{a.category_name}</Badge>
                  <Button variant="outline" size="sm" onClick={() => handleUpvote(a.id)}>
                    <ThumbsUp className="h-3.5 w-3.5" /> Helpful ({a.helpful_count})
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </Layout>
  );
}
