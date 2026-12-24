/**
 * Frontend REST API client for the Agentic Document Fraud Detection Framework.
 */

const API_BASE_URL = import.meta.env?.VITE_API_URL || "/api/v1";

export interface UserToken {
  access_token: string;
  user_id: string;
  name: string;
  role: string;
}

export interface Case {
  case_id: string;
  applicant_ref: string;
  status: string;
  created_at: string;
  document_count: number;
}

export interface RiskReport {
  report_id: string;
  case_id: string;
  composite_score: number;
  risk_tier: "LOW" | "MEDIUM" | "HIGH";
  risk_label: string;
  requires_review: boolean;
  reasoning_text: string;
  anomalies: Array<{
    agent: string;
    category: string;
    severity: string;
    description: string;
    bbox?: number[];
  }>;
  confidence_values: Record<string, number>;
  annotated_image_path?: string;
  generated_at: string;
}

export class ApiClient {
  private token: string | null = null;

  setToken(token: string | null) {
    this.token = token;
    if (token) {
      localStorage.setItem("auth_token", token);
    } else {
      localStorage.removeItem("auth_token");
    }
  }

  getToken(): string | null {
    if (!this.token) {
      this.token = localStorage.getItem("auth_token");
    }
    return this.token;
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      ...(options.headers as Record<string, string>),
    };

    const token = this.getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    if (!(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }

    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers,
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(err.detail || "API request failed");
    }

    return response.json();
  }

  // Auth
  async login(name: string, password: string): Promise<UserToken> {
    const res = await this.request<UserToken>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ name, password }),
    });
    this.setToken(res.access_token);
    return res;
  }

  // Cases
  async createCase(applicant_ref: string): Promise<Case> {
    return this.request<Case>("/cases", {
      method: "POST",
      body: JSON.stringify({ applicant_ref }),
    });
  }

  async listCases(): Promise<Case[]> {
    return this.request<Case[]>("/cases");
  }

  async uploadDocument(caseId: string, docType: string, file: File): Promise<any> {
    const formData = new FormData();
    formData.append("doc_type", docType);
    formData.append("file", file);

    return this.request(`/cases/${caseId}/documents`, {
      method: "POST",
      body: formData,
    });
  }

  async processCase(caseId: string): Promise<any> {
    return this.request(`/cases/${caseId}/process`, {
      method: "POST",
    });
  }

  async getCaseStatus(caseId: string): Promise<any> {
    return this.request(`/cases/${caseId}/status`);
  }

  async getCaseReport(caseId: string): Promise<RiskReport> {
    return this.request<RiskReport>(`/cases/${caseId}/report`);
  }

  async submitReview(caseId: string, decision: string, remarks: string): Promise<any> {
    return this.request(`/cases/${caseId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, remarks }),
    });
  }

  // Admin
  async getAdminConfig(): Promise<any> {
    return this.request("/admin/config");
  }

  async updateAdminConfig(update: any): Promise<any> {
    return this.request("/admin/config", {
      method: "PUT",
      body: JSON.stringify(update),
    });
  }

  async runEvaluation(): Promise<any> {
    return this.request("/admin/evaluate", { method: "POST" });
  }

  async runAblation(disabledAgents: string[]): Promise<any> {
    return this.request("/admin/ablation", {
      method: "POST",
      body: JSON.stringify({ disabled_agents: disabledAgents }),
    });
  }

  // Compliance
  async getComplianceReports(riskTier?: string): Promise<any[]> {
    const q = riskTier ? `?risk_tier=${riskTier}` : "";
    return this.request(`/compliance/reports${q}`);
  }

  async getComplianceAuditLog(): Promise<any[]> {
    return this.request("/compliance/audit-log");
  }
}

export const api = new ApiClient();
