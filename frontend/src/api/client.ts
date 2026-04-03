const TOKEN_KEY = "ecc_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

async function apiFetch<T>(
  path: string,
  options: RequestInit & { json?: unknown; formData?: FormData } = {},
): Promise<T> {
  const { json, formData, ...rest } = options;
  const headers: Record<string, string> = { ...(rest.headers as Record<string, string>) };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  let body: BodyInit | undefined = rest.body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }
  if (formData) {
    body = formData;
  }
  const res = await fetch(path, { ...rest, headers, body });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      if (j.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type");
  if (ct && ct.includes("application/json")) {
    return (await res.json()) as T;
  }
  return undefined as T;
}

export type User = { id: string; email: string; created_at: string };

export async function register(email: string, password: string): Promise<User> {
  return apiFetch<User>("/api/auth/register", { method: "POST", json: { email, password } });
}

export async function login(email: string, password: string): Promise<{ access_token: string }> {
  return apiFetch("/api/auth/login", { method: "POST", json: { email, password } });
}

export async function forgotPassword(
  email: string,
): Promise<{ message: string; reset_token: string | null }> {
  return apiFetch("/api/auth/forgot-password", { method: "POST", json: { email } });
}

export async function resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
  return apiFetch("/api/auth/reset-password", { method: "POST", json: { token, new_password: newPassword } });
}

export type Release = {
  id: string;
  title: string;
  owner_id: string;
  created_at: string;
  updated_at: string;
};

export async function listReleases(): Promise<Release[]> {
  return apiFetch<Release[]>("/api/releases");
}

export async function createRelease(title: string): Promise<Release> {
  return apiFetch<Release>("/api/releases", { method: "POST", json: { title } });
}

export async function getRelease(id: string): Promise<Release> {
  return apiFetch<Release>(`/api/releases/${id}`);
}

export type Material = {
  id: string;
  release_id: string;
  type: string;
  link_url: string | null;
  note_text: string | null;
  file_original_name: string | null;
  download_url: string | null;
  created_at: string;
};

export async function listMaterials(releaseId: string): Promise<Material[]> {
  return apiFetch<Material[]>(`/api/releases/${releaseId}/materials`);
}

export async function addLink(releaseId: string, linkUrl: string): Promise<Material> {
  return apiFetch<Material>(`/api/releases/${releaseId}/materials/link`, {
    method: "POST",
    json: { type: "link", link_url: linkUrl },
  });
}

export async function addNote(releaseId: string, noteText: string): Promise<Material> {
  return apiFetch<Material>(`/api/releases/${releaseId}/materials/note`, {
    method: "POST",
    json: { type: "note", note_text: noteText },
  });
}

export async function addFile(releaseId: string, file: File): Promise<Material> {
  const fd = new FormData();
  fd.append("file", file);
  return apiFetch<Material>(`/api/releases/${releaseId}/materials/file`, {
    method: "POST",
    formData: fd,
  });
}

export async function deleteMaterial(releaseId: string, materialId: string): Promise<void> {
  await apiFetch(`/api/releases/${releaseId}/materials/${materialId}`, { method: "DELETE" });
}

export async function downloadMaterialFile(releaseId: string, materialId: string, filename: string): Promise<void> {
  const token = getToken();
  const res = await fetch(`/api/releases/${releaseId}/materials/${materialId}/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error("Не удалось скачать файл");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export type AIHistoryItem = {
  id: string;
  prompt: string;
  response: string;
  model_name: string | null;
  materials_context_included: boolean;
  created_at: string;
};

export async function aiChat(
  releaseId: string,
  prompt: string,
  includeMaterials: boolean,
): Promise<{ response: string; request_id: string }> {
  return apiFetch(`/api/releases/${releaseId}/ai/chat`, {
    method: "POST",
    json: { prompt, include_materials: includeMaterials },
  });
}

export async function aiHistory(releaseId: string): Promise<AIHistoryItem[]> {
  return apiFetch(`/api/releases/${releaseId}/ai/history`);
}
