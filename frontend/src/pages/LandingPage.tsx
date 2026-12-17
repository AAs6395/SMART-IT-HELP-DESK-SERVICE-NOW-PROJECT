import { Link } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  BrainCircuit,
  Clock,
  Lock,
  Server,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Button, Card, CardContent } from "@/components/ui/primitives";
import { useTheme } from "@/context/ThemeContext";

export function LandingPage() {
  const { theme, toggleTheme } = useTheme();

  const features = [
    {
      icon: BrainCircuit,
      title: "ML Ticket Triage & SLA Prediction",
      desc: "Compares 5 ML classifiers across 10 IT categories, predicts priority with human review on Critical, and forecasts SLA breach risk without data leakage.",
    },
    {
      icon: Bot,
      title: "9-Agent LangGraph Workflow",
      desc: "Ticket Understanding, Classification, Priority, Knowledge Retrieval, Resolution, Assignment, Verification, Escalation, and Supervisor orchestration.",
    },
    {
      icon: Sparkles,
      title: "Hybrid Qdrant RAG Knowledge Base",
      desc: "Combines dense embeddings and BM25 sparse search with reranking, metadata filtering, and verifiable source citations.",
    },
    {
      icon: Server,
      title: "ServiceNow REST Synchronization",
      desc: "Bidirectional incident sync, assignment group mapping, retry & rate-limit handling, and clearly labelled Mock Mode.",
    },
    {
      icon: Lock,
      title: "Enterprise Security & Human Gates",
      desc: "JWT RBAC, PII/secret redaction, prompt injection defense, audit logs, and mandatory human approval for sensitive actions.",
    },
    {
      icon: Clock,
      title: "Real-Time SLA & Duplicate Detection",
      desc: "Cosine-similarity duplicate detection prevents redundant tickets while live SLA countdowns protect response targets.",
    },
  ];

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card/80 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5 font-bold text-lg">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <span>ResolveDesk AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="sm" onClick={toggleTheme}>
              {theme === "dark" ? "Light Mode" : "Dark Mode"}
            </Button>
            <Link to="/login">
              <Button variant="outline" size="sm">Sign In</Button>
            </Link>
            <Link to="/register">
              <Button size="sm">Get Started</Button>
            </Link>
          </div>
        </div>
      </header>

      <section className="max-w-7xl mx-auto px-6 py-20 text-center">
        <div className="inline-flex items-center gap-2 rounded-full border bg-primary/10 px-4 py-1.5 text-xs font-semibold text-primary mb-6">
          <Sparkles className="h-3.5 w-3.5" />
          <span>Enterprise AI IT Service Management &amp; ServiceNow Automation</span>
        </div>
        <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight max-w-4xl mx-auto">
          Resolve IT Incidents Faster with{" "}
          <span className="text-primary">Agentic AI &amp; Hybrid RAG</span>
        </h1>
        <p className="mt-6 text-lg text-muted-foreground max-w-2xl mx-auto">
          ResolveDesk AI unifies Scikit-learn &amp; XGBoost ticket triage, Qdrant hybrid retrieval,
          LangGraph multi-agent reasoning, human-in-the-loop safety gates, and ServiceNow REST integration.
        </p>
        <div className="mt-10 flex flex-wrap justify-center gap-4">
          <Link to="/login">
            <Button size="lg">
              Launch Workspace <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
          <Link to="/register">
            <Button variant="outline" size="lg">
              Employee Registration
            </Button>
          </Link>
        </div>

        <div className="mt-20 grid gap-6 md:grid-cols-2 lg:grid-cols-3 text-left">
          {features.map((f) => {
            const Icon = f.icon;
            return (
              <Card key={f.title} className="hover:border-primary/50 transition-colors">
                <CardContent className="p-6">
                  <div className="h-10 w-10 rounded-lg bg-primary/10 text-primary flex items-center justify-center mb-4">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="font-semibold text-base mb-2">{f.title}</h3>
                  <p className="text-sm text-muted-foreground leading-relaxed">{f.desc}</p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>
    </div>
  );
}
