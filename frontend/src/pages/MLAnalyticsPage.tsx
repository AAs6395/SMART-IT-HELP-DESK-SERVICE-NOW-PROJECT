import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BrainCircuit, RefreshCw } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";

export function MLAnalyticsPage() {
  const [mlData, setMlData] = useState<any>(null);
  const [ragData, setRagData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const load = (freshRag = false) => {
    setLoading(true);
    Promise.all([
      api.get("/ml/evaluation"),
      api.get(`/kb/evaluation?run_fresh=${freshRag}`),
    ])
      .then(([mlRes, ragRes]) => {
        setMlData(mlRes.data);
        setRagData(ragRes.data);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load(false);
  }, []);

  if (loading) {
    return (
      <Layout>
        <Spinner label="Loading real ML & RAG evaluation metrics..." />
      </Layout>
    );
  }

  const report = mlData?.evaluation_report || {};
  const cls = report.ticket_classification || {};
  const comparison = cls.comparison || [];
  const prio = report.priority_prediction || {};
  const sla = report.sla_breach_prediction || {};
  const ragMetrics = ragData?.metrics || {};

  return (
    <Layout>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">ML &amp; RAG Evaluation Analytics</h1>
          <p className="text-sm text-muted-foreground">
            Actual measured model performance from `ml/artifacts/evaluation_report.json` and `rag_evaluation.json`.
          </p>
        </div>
        <Button variant="outline" onClick={() => load(true)}>
          <RefreshCw className="h-4 w-4" /> Re-evaluate RAG
        </Button>
      </div>

      <div className="grid gap-4 sm:grid-cols-4 mb-6">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Selected Classifier</p>
            <p className="text-lg font-bold mt-1">{cls.best_algorithm}</p>
            <Badge variant="success" className="mt-1">Val Macro-F1: {cls.validation_macro_f1}</Badge>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Priority Predictor</p>
            <p className="text-lg font-bold mt-1">{((prio.accuracy || 0) * 100).toFixed(1)}% Acc</p>
            <Badge variant="info" className="mt-1">ROC-AUC: {prio.roc_auc}</Badge>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">SLA Breach Predictor</p>
            <p className="text-lg font-bold mt-1">{((sla.accuracy || 0) * 100).toFixed(1)}% Acc</p>
            <Badge variant="warning" className="mt-1">ROC-AUC: {sla.roc_auc}</Badge>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">RAG Faithfulness</p>
            <p className="text-lg font-bold mt-1">{((ragMetrics.faithfulness || 0) * 100).toFixed(1)}%</p>
            <Badge variant="success" className="mt-1">Ctx Recall: {ragMetrics.context_recall}</Badge>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2 mb-6">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BrainCircuit className="h-5 w-5 text-primary" /> 5-Model Classifier Comparison (Test Macro F1 &amp; ROC-AUC)
            </CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparison}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="algorithm" tick={{ fontSize: 10 }} />
                <YAxis domain={[0.8, 1]} />
                <Tooltip />
                <Bar dataKey="macro_f1" name="Macro F1" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="roc_auc" name="ROC-AUC" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>RAG Pipeline Evaluation Metrics</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {[
              ["Context Precision", ragMetrics.context_precision],
              ["Context Recall", ragMetrics.context_recall],
              ["Citation Correctness", ragMetrics.citation_correctness],
              ["Answer Relevance", ragMetrics.answer_relevance],
              ["Faithfulness", ragMetrics.faithfulness],
            ].map(([label, val]) => (
              <div key={String(label)}>
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-medium">{label}</span>
                  <span className="font-mono">{((Number(val) || 0) * 100).toFixed(1)}%</span>
                </div>
                <div className="h-2 rounded-full bg-secondary overflow-hidden">
                  <div
                    className="h-full bg-primary"
                    style={{ width: `${Math.min(100, (Number(val) || 0) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Classifier Benchmark Table (Dataset: {report.dataset?.deduplicated_rows} deduplicated tickets)</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="pb-2">Algorithm</th>
                  <th className="pb-2">Accuracy</th>
                  <th className="pb-2">Precision</th>
                  <th className="pb-2">Recall</th>
                  <th className="pb-2">Macro F1</th>
                  <th className="pb-2">ROC-AUC</th>
                  <th className="pb-2">Latency (ms/ticket)</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {comparison.map((row: any) => (
                  <tr key={row.algorithm}>
                    <td className="py-2.5 font-medium">{row.algorithm}</td>
                    <td className="py-2.5">{row.accuracy}</td>
                    <td className="py-2.5">{row.precision}</td>
                    <td className="py-2.5">{row.recall}</td>
                    <td className="py-2.5">{row.macro_f1}</td>
                    <td className="py-2.5">{row.roc_auc}</td>
                    <td className="py-2.5">{row.prediction_latency_ms} ms</td>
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
