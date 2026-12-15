import { http } from "@/utils/http";

export type Option = {
  id: number;
  name?: string;
  code?: string;
  username?: string;
  label?: string;
};
export type Competition = import("./numbering").Selection & {
  number_rule_name: string;
  number_rule_version: string;
  number_rule_status: string;
  id: number;
  name: string;
  active: boolean;
  created_at: string;
  created_by_name: string;
  departments: number[];
  department_names: string[];
  collaborators: number[];
  collaborator_names: string[];
  award_presets: string[];
};
export type Batch = {
  id: number;
  name: string;
  status: string;
  current_version: number;
  competition: number;
  competition_name: string;
  team_count: number;
  approval_summary: { approved: number; total: number };
};
export type Approval = {
  id: number;
  can_withdraw?: boolean;
  batch_id: number;
  batch_name: string;
  version_number: number;
  department: number;
  department_name: string;
  competition_name: string;
  decision: string | null;
  can_review: boolean;
  seal_version: number | null;
  seal_label: string;
  seal_selected: boolean;
  decision_detail?: {
    actor: string;
    comment: string;
    issue_rows: number[];
    created_at: string;
  };
};
export type Certificate = {
  id: number;
  number: string;
  status: string;
  competition_name: string;
  batch_name: string;
  batch_id: number;
  team_name: string;
  award_name: string;
  published_at: string;
};
export type Template = {
  id: number;
  can_edit?: boolean;
  can_manage?: boolean;
  scope: "department" | "personal";
  is_mine: boolean;
  name: string;
  department: number;
  department_name: string;
  published: boolean;
  latest_version?: {
    id: number;
    number: number;
    canvas: {
      page?: { width: number; height: number };
      layers?: Array<Record<string, unknown>>;
      [key: string]: unknown;
    };
    summary?: {
      engine: string;
      page: { width: number; height: number };
      element_count: number;
    };
  };
};
export type Seal = {
  id: number;
  name: string;
  department: number;
  department_name: string;
  active: boolean;
  versions: Array<{
    id: number;
    number: number;
    sha256: string;
    created_at: string;
  }>;
};

export const listDepartments = () =>
  http.get<Option[], never>("/api/v1/departments/");
export const createDepartment = (data: object) =>
  http.post<Option, object>("/api/v1/departments/", { data });
export const listUsers = () => http.get<Option[], never>("/api/v1/users/");
export const listCompetitions = () =>
  http.get<Competition[], never>("/api/v1/competitions/");
export const createCompetition = (data: object) =>
  http.post<Competition, object>("/api/v1/competitions/", { data });
export const updateCompetition = (id: number, data: object) =>
  http.request<Competition>("patch", `/api/v1/competitions/${id}/`, { data });
export const currentUser = () =>
  http.get<
    {
      username: string;
      isSuperuser: boolean;
      roles: string[];
      managedDepartmentIds: number[];
    },
    never
  >("/api/v1/auth/me/");
export type CertificateFont = {
  id: string;
  sort_order: number;
  name: string;
  url: string;
  builtin: boolean;
  active: boolean;
  license: string;
  sha256: string;
};
export const listFonts = () =>
  http.get<CertificateFont[], never>("/api/v1/fonts/");
export const manageFonts = () =>
  http.get<CertificateFont[], never>("/api/v1/fonts/?include_inactive=1");
export const reorderFonts = (ids: string[]) =>
  http.post<CertificateFont[], object>("/api/v1/fonts/order/", {
    data: { ids }
  });
export const updateFont = (id: string, data: object) =>
  http.request<CertificateFont>("patch", `/api/v1/fonts/${id}/`, { data });
export const importFont = (data: FormData) =>
  http.post<CertificateFont, FormData>("/api/v1/fonts/", {
    data,
    headers: { "Content-Type": "multipart/form-data" }
  });
export const layoutTemplate = (canvas: object) =>
  http.post<any, object>("/api/v1/templates/layout/", {
    data: { canvas },
    headers: { "X-Quiet-Errors": "1" }
  });
export const certificateDetail = (id: number) =>
  http.get<any, never>(`/api/v1/certificates/${id}/`);
export const listLogs = (page = 1, search = "") =>
  http.get<any, never>("/api/v1/logs/", { params: { page, search } });
export const logDetail = (id: number) =>
  http.get<any, never>(`/api/v1/logs/${id}/`);
export const markNotificationRead = (id: number) =>
  http.request<any>("patch", `/api/v1/notifications/${id}/`, {
    data: { read_at: new Date().toISOString() }
  });
export const listBatches = () => http.get<Batch[], never>("/api/v1/batches/");
export const createBatch = (data: object) =>
  http.post<Batch, object>("/api/v1/batches/", { data });
export const batchDetail = (id: number, page = 1) =>
  http.get<any, never>(`/api/v1/batches/${id}/detail/`, {
    params: { page, page_size: 50 }
  });
export const submitBatch = (
  id: number,
  expectedVersion?: number,
  expectedNumbering?: string
) =>
  http.post<any, object>(`/api/v1/batches/${id}/submit/`, {
    data: {
      expected_version: expectedVersion,
      expected_numbering: expectedNumbering
    },
    timeout: 120000
  });
export const batchProgress = (id: number) =>
  http.get<any, never>(`/api/v1/batches/${id}/progress/`);
export const importAwards = (
  id: number,
  file: File,
  expectedVersion: number
) => {
  const data = new FormData();
  data.append("file", file);
  data.append("expected_version", String(expectedVersion));
  return http.post<any, FormData>(`/api/v1/batches/${id}/import/`, {
    data,
    headers: { "Content-Type": "multipart/form-data" }
  });
};
export const listApprovals = (scope?: string) =>
  http.get<Approval[], never>(
    `/api/v1/approvals/${scope ? "?scope=" + scope : ""}`
  );
export const withdrawApproval = (id: number, reason: string) =>
  http.post<{ withdrawn: boolean; voided_certificates: number }, object>(
    `/api/v1/approvals/${id}/withdraw/`,
    { data: { reason } }
  );
export const decideApproval = (
  id: number,
  decision: string,
  comment: string,
  options: object = {}
) =>
  http.post<any, object>(`/api/v1/approvals/${id}/decide/`, {
    data: { decision, comment, ...options }
  });
export const chooseApprovalSeal = (
  id: number,
  seal_version: number,
  expected_seal_version: number | null
) =>
  http.post<Approval, object>(`/api/v1/approvals/${id}/seal/`, {
    data: { seal_version, expected_seal_version }
  });
export const bulkDecideApprovals = (data: object) =>
  http.post<{ count: number }, object>("/api/v1/approvals/bulk-decide/", {
    data,
    timeout: 120000
  });
export const listCertificates = (
  page = 1,
  pageSize = 20,
  search = "",
  batch?: number
) =>
  http.get<{ count: number; results: Certificate[] }, never>(
    "/api/v1/certificates/",
    { params: { page, page_size: pageSize, search, batch } }
  );
export type CertificateBatch = {
  id: number;
  name: string;
  competition_name: string;
  certificate_count: number;
  active_count: number;
  last_issued: string;
};
export const listCertificateBatches = (page = 1, pageSize = 20, search = "") =>
  http.get<{ count: number; results: CertificateBatch[] }, never>(
    "/api/v1/certificates/batches/",
    { params: { page, page_size: pageSize, search } }
  );
export const bulkAction = (
  resource: string,
  operation: string,
  ids: Array<number | string>
) =>
  http.post<{ count: number }, object>("/api/v1/management/bulk/", {
    data: { resource, operation, ids },
    timeout: 120000
  });
export const revokeCertificate = (id: number, reason: string) =>
  http.post<any, object>(`/api/v1/certificates/${id}/revoke/`, {
    data: { reason }
  });
export const listRevocations = () =>
  http.get<any[], never>("/api/v1/revocations/");
export const decideRevocation = (
  id: number,
  department: number,
  decision: string,
  comment = ""
) =>
  http.post<any, object>(`/api/v1/revocations/${id}/decide/`, {
    data: { department, decision, comment }
  });
export const bulkDecideRevocations = (data: object) =>
  http.post<{ count: number }, object>("/api/v1/revocations/bulk-decide/", {
    data,
    timeout: 120000
  });
export const listTemplates = () =>
  http.get<Template[], never>("/api/v1/templates/");
export const createTemplate = (data: object) =>
  http.post<Template, object>("/api/v1/templates/", { data });
export const copyTemplate = (id: number, data: object) =>
  http.post<Template, object>(`/api/v1/templates/${id}/copy/`, { data });
export const publishTemplate = (id: number) =>
  http.request<Template>("patch", `/api/v1/templates/${id}/`, {
    data: { published: true }
  });
export const saveTemplateVersion = (
  id: number,
  canvas: object,
  expected_version?: number
) =>
  http.post<any, object>(`/api/v1/templates/${id}/save_version/`, {
    data: { canvas, expected_version }
  });
export const listSeals = () => http.get<Seal[], never>("/api/v1/seals/");
export const createSeal = (data: object) =>
  http.post<Seal, object>("/api/v1/seals/", { data });
export const updateSeal = (id: number, data: object) =>
  http.request<Seal>("patch", `/api/v1/seals/${id}/`, { data });
export const uploadSeal = (id: number, file: File) => {
  const data = new FormData();
  data.append("file", file);
  return http.post<any, FormData>(`/api/v1/seals/${id}/upload_version/`, {
    data,
    headers: { "Content-Type": "multipart/form-data" }
  });
};
export const getChallenge = () =>
  http.get<{ question: string }, never>("/api/v1/verification/challenge/");
export const publicVerify = (data: object) =>
  http.post<any, object>("/api/v1/verification/query/", { data });
export const adminVerify = (number: string) =>
  http.post<any, object>("/api/v1/verification/admin/", { data: { number } });
export const dashboard = () => http.get<any, never>("/api/v1/dashboard/");
export const getPublicSettings = () =>
  http.get<any, never>("/api/v1/settings/public-verification/");
export const updatePublicSettings = (data: object) =>
  http.request<any>("put", "/api/v1/settings/public-verification/", { data });
export const listAccounts = () =>
  http.get<any[], never>("/api/v1/management/accounts/");
export const createAccount = (data: object) =>
  http.post<any, object>("/api/v1/management/accounts/", { data });
export const updateMembership = (data: object) =>
  http.post<any, object>("/api/v1/management/memberships/", { data });
export const emergencyIssue = (id: number, data: object) =>
  http.post<any, object>(`/api/v1/batches/${id}/emergency-issue/`, { data });
export const emergencyVoid = (id: number, data: object) =>
  http.post<any, object>(`/api/v1/certificates/${id}/emergency_void/`, {
    data
  });
