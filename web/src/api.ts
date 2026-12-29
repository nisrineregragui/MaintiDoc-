export type Doc = { document_id: string; famille: string; fabricant: string; modele: string; titre: string; version: string; langue: string };
export type Equipment = { equipment_id: string; nom: string; famille: string; document_id: string; site: string; type: string; figure: string };
export type Citation = { document_id: string; titre: string; modele: string; page: number; element_id: string; quote: string };
export type Figure = { document_id: string; titre: string; modele: string; page: number; element_id: string; caption: string };
export type Passage = { document_id: string; titre: string; fabricant: string; modele: string; page: number; element_id: string; text: string; score: number };
export type Answer = {
  status: "answered" | "needs_clarification" | "insufficient_sources"; answer: string; citations: Citation[]; uncertainties: string[];
  clarification_question: string | null; figures: Figure[]; photo: { text: string; identified_by: string; candidates: string[] } | null;
  trace: { total_s?: number; model?: string };
};
export type Draft = { equipment_id: string; title: string; description: string; digest: string };
export type Ticket = { id: number; title: string; description?: string; created_by?: string; created_at: string; equipment_id?: string };
export type Intervention = { date: string; description: string };
export type Reply = {
  thread_id: string; answer: Answer; equipment_id: string | null; history: Intervention[]; open_tickets: Ticket[]; notes: string[];
  awaiting_approval: boolean; draft: Draft | null; ticket: Ticket | null; message: string;
};
export type Plate = { text: string; fields: { label: string; value: string }[]; document_ids: string[]; equipment_ids: string[] };
export type Vision = { objet: string; observations: string[]; anomalies: string[]; incertitudes: string[]; warning: string; trace: { total_s: number; model: string } };
export type Overview = {
  reussis: number; total: number; scenarios: Record<string, { reussis: number; total: number }>;
  modeles: Record<string, string>; roles: { username: string; groups: string[] }[];
};

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

let token = sessionStorage.getItem("token") ?? "";
export const hasToken = () => !!token;
export function setToken(value: string) {
  token = value;
  if (value) sessionStorage.setItem("token", value); else sessionStorage.removeItem("token");
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let r: Response;
  try {
    r = await fetch(path, { ...init, headers });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("MaintiDoc ne répond pas. Vérifiez qu'il est démarré.", 0);
  }
  if (r.ok) return r;
  if (r.status === 401 && token) { setToken(""); window.dispatchEvent(new Event("deconnexion")); }
  const detail = await r.json().then((d) => d.detail, () => null);
  throw new ApiError(typeof detail === "string" ? detail : "La demande a échoué.", r.status);
}

export const get = <T,>(path: string): Promise<T> => request(path).then((r) => r.json());
export const post = <T,>(path: string, body: unknown): Promise<T> =>
  request(path, body instanceof FormData ? { method: "POST", body }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => r.json());

/** Les images sont protégées : elles passent par une demande authentifiée, puis restent en mémoire. */
const images = new Map<string, Promise<{ url: string; pages: number }>>();
export function image(path: string) {
  let p = images.get(path);
  if (!p) {
    p = request(path).then(async (r) => ({ url: URL.createObjectURL(await r.blob()), pages: Number(r.headers.get("X-Page-Count") ?? 0) }));
    p.catch(() => images.delete(path));
    images.set(path, p);
  }
  return p;
}
export function forgetImages() {
  images.forEach((p) => p.then((i) => URL.revokeObjectURL(i.url), () => {}));
  images.clear();
}
