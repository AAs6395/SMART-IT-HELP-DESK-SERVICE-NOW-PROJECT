import React, { useState } from "react";
import { Bot, Send, ShieldAlert } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { api } from "@/lib/api";

interface ChatMsg {
  role: "user" | "assistant";
  text: string;
  citations?: string[];
  injectionBlocked?: boolean;
}

export function AIAssistantPage() {
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "assistant",
      text: "Hello! I am ResolveDesk AI Support Assistant. Ask me any IT troubleshooting question and I will search our verified Knowledge Base with citations.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const sendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading) return;
    const text = input.trim();
    setMessages((prev) => [...prev, { role: "user", text }]);
    setInput("");
    setLoading(true);
    try {
      const res = await api.post("/kb/chat", { message: text });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.data.reply,
          citations: res.data.citations,
          injectionBlocked: res.data.injection_blocked,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">AI Support Assistant</h1>
        <p className="text-sm text-muted-foreground">
          Hybrid Qdrant RAG + Gemini/Ollama assistant with source citations and prompt-injection defense.
        </p>
      </div>

      <Card className="max-w-4xl">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bot className="h-5 w-5 text-primary" /> ResolveDesk AI Chat
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="h-[420px] overflow-y-auto space-y-4 rounded-lg border bg-background p-4 mb-4">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[82%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : "bg-secondary text-secondary-foreground"
                  }`}
                >
                  {m.injectionBlocked && (
                    <div className="flex items-center gap-1.5 text-rose-500 font-semibold text-xs mb-1">
                      <ShieldAlert className="h-4 w-4" /> Prompt Injection Blocked
                    </div>
                  )}
                  <p>{m.text}</p>
                  {m.citations && m.citations.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2 pt-2 border-t border-border/50">
                      {m.citations.map((c, i) => (
                        <Badge key={i} variant="info">{c}</Badge>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && <p className="text-xs text-muted-foreground">Searching Knowledge Base &amp; verifying citations...</p>}
          </div>

          <form onSubmit={sendMessage} className="flex gap-2">
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about VPN timeouts, PostgreSQL pools, MFA reset, Kubernetes CrashLoopBackOff..."
            />
            <Button type="submit" disabled={loading}>
              <Send className="h-4 w-4" /> Send
            </Button>
          </form>
        </CardContent>
      </Card>
    </Layout>
  );
}
