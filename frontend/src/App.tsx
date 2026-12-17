import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { Spinner } from "@/components/ui/primitives";
import { LandingPage } from "@/pages/LandingPage";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { EmployeeDashboard } from "@/pages/EmployeeDashboard";
import { SupportDashboard } from "@/pages/SupportDashboard";
import { AdminDashboard } from "@/pages/AdminDashboard";
import { CreateTicketPage } from "@/pages/CreateTicketPage";
import { TicketListPage } from "@/pages/TicketListPage";
import { TicketDetailPage } from "@/pages/TicketDetailPage";
import { AIAssistantPage } from "@/pages/AIAssistantPage";
import { KnowledgeBasePage } from "@/pages/KnowledgeBasePage";
import { SLAMonitoringPage } from "@/pages/SLAMonitoringPage";
import { MLAnalyticsPage } from "@/pages/MLAnalyticsPage";
import { ServiceNowPage } from "@/pages/ServiceNowPage";
import { AdminUsersPage } from "@/pages/AdminUsersPage";
import { AuditLogsPage } from "@/pages/AuditLogsPage";

function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode;
  roles?: Array<"employee" | "support" | "admin">;
}) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Verifying session..." />;
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route path="/employee/dashboard" element={<ProtectedRoute><EmployeeDashboard /></ProtectedRoute>} />
      <Route path="/support/dashboard" element={<ProtectedRoute roles={["support", "admin"]}><SupportDashboard /></ProtectedRoute>} />
      <Route path="/admin/dashboard" element={<ProtectedRoute roles={["admin"]}><AdminDashboard /></ProtectedRoute>} />

      <Route path="/tickets" element={<ProtectedRoute><TicketListPage /></ProtectedRoute>} />
      <Route path="/tickets/new" element={<ProtectedRoute><CreateTicketPage /></ProtectedRoute>} />
      <Route path="/tickets/:id" element={<ProtectedRoute><TicketDetailPage /></ProtectedRoute>} />

      <Route path="/assistant" element={<ProtectedRoute><AIAssistantPage /></ProtectedRoute>} />
      <Route path="/knowledge-base" element={<ProtectedRoute><KnowledgeBasePage /></ProtectedRoute>} />
      <Route path="/sla-monitoring" element={<ProtectedRoute><SLAMonitoringPage /></ProtectedRoute>} />

      <Route path="/ml-analytics" element={<ProtectedRoute roles={["support", "admin"]}><MLAnalyticsPage /></ProtectedRoute>} />
      <Route path="/integrations/servicenow" element={<ProtectedRoute roles={["support", "admin"]}><ServiceNowPage /></ProtectedRoute>} />

      <Route path="/admin/users" element={<ProtectedRoute roles={["admin"]}><AdminUsersPage /></ProtectedRoute>} />
      <Route path="/admin/audit-logs" element={<ProtectedRoute roles={["admin"]}><AuditLogsPage /></ProtectedRoute>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}
