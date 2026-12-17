import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("resolvedesk_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original?._retry) {
      const refresh = localStorage.getItem("resolvedesk_refresh_token");
      if (refresh && !String(original?.url || "").includes("/auth/login")) {
        original._retry = true;
        try {
          const res = await axios.post(`${API_BASE_URL}/auth/refresh`, { refresh_token: refresh });
          localStorage.setItem("resolvedesk_access_token", res.data.access_token);
          localStorage.setItem("resolvedesk_refresh_token", res.data.refresh_token);
          original.headers.Authorization = `Bearer ${res.data.access_token}`;
          return api(original);
        } catch {
          localStorage.removeItem("resolvedesk_access_token");
          localStorage.removeItem("resolvedesk_refresh_token");
        }
      }
    }
    return Promise.reject(error);
  }
);

export interface User {
  id: number;
  name: string;
  email: string;
  role: "employee" | "support" | "admin";
  department?: string;
  phone?: string;
  team_id?: number | null;
  skills: string[];
  is_active: boolean;
  created_at: string;
}

export interface TicketItem {
  id: number;
  ticket_number: string;
  title: string;
  description: string;
  category_name: string;
  priority: "Low" | "Medium" | "High" | "Critical";
  status: string;
  affected_service: string;
  impact: string;
  urgency: string;
  predicted_category?: string;
  category_confidence?: number;
  predicted_priority?: string;
  priority_confidence?: number;
  requires_priority_review: boolean;
  sentiment_label?: string;
  sentiment_score?: number;
  sla_breach_risk?: number;
  sla_breach_predicted: boolean;
  ai_recommended_solution?: string;
  ai_citations: string[];
  duplicate_of_ticket_id?: number | null;
  similarity_score?: number | null;
  creator_name?: string;
  assignee_name?: string;
  assigned_team_name?: string;
  sla_deadline?: string;
  sla_state: string;
  sla_seconds_remaining: number;
  resolution_notes?: string;
  servicenow_sys_id?: string;
  servicenow_number?: string;
  servicenow_sync_status: string;
  created_at: string;
}
