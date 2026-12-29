import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, forgetImages, get, hasToken, post, setToken, type Doc, type Equipment, type Intervention, type Overview,
  type Passage, type Plate, type Reply, type Ticket, type Vision } from "./api";

export type Page = "dashboard" | "assistant" | "recherche" | "vision" | "interventions" | "equipements" | "tickets" | "roles" | "parametres";
export type StepState = "todo" | "run" | "done" | "skip" | "warn";
export const STEPS = ["Identification", "Lecture plaque", "Recherche manuels", "Diagnostic assisté", "Plan d'intervention", "Validation humaine"];
const TODO: StepState[] = STEPS.map(() => "todo");

export type Records = Record<string, { history: Intervention[]; tickets: Ticket[] }>;
export type Opened = { document_id: string; titre: string; page: number; quote?: string };
export type Turn = { id: number; question: string; machine: string | null; reply?: Reply; passages?: Passage[]; error?: string };
type Photo = { file: File; url: string; plate?: Plate; vision?: Vision; reading: boolean; describing: boolean; error?: string };

const fail = (e: unknown) => (e instanceof ApiError ? e.message : "Une erreur est survenue.");

function useMaintiDoc() {
  const [user, setUser] = useState(hasToken() ? sessionStorage.getItem("user") ?? "" : "");
  const [page, setPage] = useState<Page>("dashboard");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [parc, setParc] = useState<Equipment[]>([]);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [records, setRecords] = useState<Records>({});
  const [selected, setSelected] = useState("");
  const [scoped, setScoped] = useState(true);
  const [photo, setPhotoState] = useState<Photo | null>(null);
  const [steps, setSteps] = useState<StepState[]>(TODO);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [notice, setNotice] = useState("");
  const [viewer, setViewer] = useState<Opened | null>(null);
  const [recent, setRecent] = useState<Opened[]>([]);
  const session = useRef(0); // une réponse arrivée après une déconnexion est ignorée
  const photoId = useRef(0);

  const machine = parc.find((e) => e.equipment_id === selected);
  const last = turns.at(-1);

  const logout = useCallback(() => {
    session.current++;
    photoId.current++;
    setToken(""); sessionStorage.removeItem("user"); forgetImages();
    setUser(""); setDocs([]); setParc([]); setOverview(null); setRecords({}); setSelected(""); setTurns([]); setSteps(TODO);
    setBusy(false); setDeciding(false); setViewer(null); setNotice(""); setPage("dashboard"); setScoped(true);
    setPhotoState((p) => { if (p) URL.revokeObjectURL(p.url); return null; });
  }, []);
  useEffect(() => { window.addEventListener("deconnexion", logout); return () => window.removeEventListener("deconnexion", logout); }, [logout]);

  const refresh = useCallback(async (list: Equipment[]) => {
    const mine = session.current;
    try {
      const rows = await Promise.all(list.map(async (e) => [e.equipment_id, {
        history: await get<Intervention[]>(`/equipment/${e.equipment_id}/history`), tickets: await get<Ticket[]>(`/equipment/${e.equipment_id}/tickets`),
      }] as const));
      if (mine === session.current) setRecords(Object.fromEntries(rows));
    } catch (e) { if (mine === session.current) setNotice(fail(e)); }
  }, []);

  useEffect(() => {
    if (!user) return;
    const mine = session.current;
    setRecent(JSON.parse(localStorage.getItem(`recent-${user}`) ?? "[]"));
    Promise.all([get<Doc[]>("/documents"), get<Equipment[]>("/equipment"), get<Overview>("/overview")]).then(([d, e, o]) => {
      if (mine !== session.current) return;
      setDocs(d); setParc(e); setOverview(o); setSelected((s) => s || (e[0]?.equipment_id ?? "")); refresh(e);
    }, (e) => { if (mine === session.current) setNotice(fail(e)); });
  }, [user, refresh]);

  async function login(username: string, password: string) {
    const r = await post<{ access_token: string }>("/login", { username, password });
    setToken(r.access_token); sessionStorage.setItem("user", username); setUser(username);
  }

  function open(o: Opened) {
    setViewer(o);
    setRecent((old) => {
      const next = [{ document_id: o.document_id, titre: o.titre, page: o.page }, ...old.filter((r) => r.document_id !== o.document_id)].slice(0, 6);
      localStorage.setItem(`recent-${user}`, JSON.stringify(next));
      return next;
    });
  }

  function select(id: string) { setSelected(id); setScoped(true); }

  async function addPhoto(file: File | null) {
    const id = ++photoId.current, mine = session.current;
    const live = () => id === photoId.current && mine === session.current;
    setPhotoState((p) => { if (p) URL.revokeObjectURL(p.url); return file ? { file, url: URL.createObjectURL(file), reading: true, describing: false } : null; });
    if (!file) return;
    const form = new FormData(); form.append("photo", file);
    try {
      const plate = await post<Plate>("/plate", form);
      if (!live()) return;
      setPhotoState((p) => p && { ...p, plate, reading: false });
      if (plate.equipment_ids.length === 1) select(plate.equipment_ids[0]);
      else setScoped(false); // machine non établie : ne pas garder le contexte précédent par erreur
    } catch (e) { if (live()) setPhotoState((p) => p && { ...p, reading: false, error: fail(e) }); }
  }

  async function describe() {
    if (!photo || photo.describing) return;
    const id = photoId.current, mine = session.current;
    const live = () => id === photoId.current && mine === session.current;
    setPhotoState({ ...photo, describing: true, error: undefined });
    const form = new FormData(); form.append("photo", photo.file);
    try {
      const vision = await post<Vision>("/describe-photo", form);
      if (live()) setPhotoState((p) => p && { ...p, vision, describing: false });
    } catch (e) { if (live()) setPhotoState((p) => p && { ...p, describing: false, error: fail(e) }); }
  }

  async function run(text: string) {
    const question = text.trim();
    if (question.length < 3 || busy || photo?.reading) return;
    const mine = session.current, id = Date.now();
    const live = () => mine === session.current;
    const step = (changes: Record<number, StepState>) => setSteps((s) => s.map((v, i) => changes[i] ?? v));
    const update = (t: Partial<Turn>) => setTurns((all) => all.map((x) => (x.id === id ? { ...x, ...t } : x)));

    const named = question.match(/\b(pompe|comp)[\s_-]?0?(\d)\b/i);
    const cited = named && parc.find((e) => e.equipment_id === `${named[1].toUpperCase()}-0${named[2]}`);
    const target = cited || (scoped && !named ? machine : undefined);
    if (cited) select(cited.equipment_id);
    const plateDoc = photo?.plate?.document_ids.length === 1 ? photo.plate.document_ids[0] : undefined;

    setBusy(true); setNotice("");
    setTurns((all) => [...all, { id, question, machine: target?.equipment_id ?? null }]);
    setSteps(["done", photo?.plate ? "done" : "skip", "run", "todo", "todo", "todo"]);
    if (!target && !plateDoc) step({ 0: "skip" });
    try {
      try {
        const passages = await post<Passage[]>("/search", { question, document_id: target?.document_id ?? plateDoc ?? null });
        if (!live()) return;
        update({ passages }); step({ 2: passages.length ? "done" : "warn", 3: "run" });
      } catch (e) {
        if (!live()) return;
        if (e instanceof ApiError && e.status === 401) throw e;
        step({ 2: "warn", 3: "run" }); // la rédaction peut encore aboutir
      }
      let reply: Reply;
      if (!target && photo) {
        const form = new FormData(); form.append("photo", photo.file); form.append("question", question);
        reply = await post<Reply>("/agent/ask-photo", form);
      } else reply = await post<Reply>("/agent/ask", { question, equipment_id: target?.equipment_id ?? null });
      if (!live()) return;
      update({ reply });
      if (reply.equipment_id) select(reply.equipment_id);
      step({ 0: reply.equipment_id || target ? "done" : "skip", 3: reply.answer.status === "answered" ? "done" : "warn",
        4: reply.equipment_id ? "done" : "skip", 5: reply.awaiting_approval ? "run" : "skip" });
    } catch (e) {
      if (live()) { update({ error: fail(e) }); setSteps((s) => s.map((v) => (v === "run" ? "warn" : v))); }
    } finally { if (live()) setBusy(false); }
  }

  async function decide(approved: boolean) {
    const turn = last, draft = turn?.reply?.draft;
    if (!turn?.reply || !draft || deciding) return;
    const mine = session.current;
    setDeciding(true); setNotice("");
    try {
      const reply = await post<Reply>(`/agent/${turn.reply.thread_id}/decision`, { approved, digest: draft.digest });
      if (mine !== session.current) return;
      setTurns((all) => all.map((x) => (x.id === turn.id ? { ...x, reply } : x)));
      setSteps((s) => s.map((v, i) => (i === 5 ? (reply.ticket ? "done" : "skip") : v)));
      refresh(parc);
    } catch (e) { if (mine === session.current) setNotice(fail(e)); } finally { if (mine === session.current) setDeciding(false); }
  }

  const tickets = parc.flatMap((e) => (records[e.equipment_id]?.tickets ?? []).map((t) => ({ ...t, equipment_id: e.equipment_id })));
  return { user, login, logout, page, setPage, docs, parc, overview, records, tickets, machine, select, scoped, setScoped, photo, addPhoto, describe,
    steps, turns, last, busy, deciding, run, decide, notice, setNotice, viewer, setViewer, open, recent };
}

const Ctx = createContext<ReturnType<typeof useMaintiDoc> | null>(null);
export const Provider = ({ children }: { children: ReactNode }) => <Ctx.Provider value={useMaintiDoc()}>{children}</Ctx.Provider>;
export const useApp = () => useContext(Ctx)!;
