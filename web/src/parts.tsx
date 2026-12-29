import { AlertTriangle, BookOpen, Check, ChevronLeft, ChevronRight, CircleCheck, ExternalLink, FileText, Loader2, Lock, ScanLine,
  Send, Ticket as TicketIcon, Trash2, Upload, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { image } from "./api";
import robot from "./assets/robot.webp";
import { STEPS, useApp, type Turn } from "./store";

export const KINDS: Record<string, string> = { centrifuge: "Pompe centrifuge", vis: "Compresseur à vis", piston: "Compresseur à piston", mobile: "Compresseur mobile" };
export const day = (d: string) => new Date(d).toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" });

export function Panel({ icon: Icon, title, extra, className = "", children }: { icon: LucideIcon; title: string; extra?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section className={`panel ${className}`} aria-label={title}>
      <header><Icon className="ico" aria-hidden /><h2>{title}</h2>{extra && <div className="extra">{extra}</div>}</header>
      <div className="body">{children}</div>
    </section>
  );
}

/** Image protégée (page de manuel ou figure). */
export function Shot({ path, alt, className }: { path: string; alt: string; className?: string }) {
  const [state, setState] = useState<{ path: string; url?: string; bad?: boolean }>({ path });
  useEffect(() => {
    let on = true;
    image(path).then((i) => on && setState({ path, url: i.url }), () => on && setState({ path, bad: true }));
    return () => { on = false; };
  }, [path]);
  if (state.path === path && state.url) return <img className={className} src={state.url} alt={alt} />;
  return <span className={`shot-wait ${className ?? ""}`}>{state.path === path && state.bad ? "Image indisponible" : <Loader2 className="spin" aria-label="Chargement" />}</span>;
}

export function Stepper() {
  const { steps } = useApp();
  return (
    <ol className="stepper" aria-label="Étapes de la mission">
      {STEPS.map((s, i) => (
        <li key={s} className={steps[i]}>
          <span className="dot">{steps[i] === "done" ? <Check /> : steps[i] === "run" ? (i === 5 ? <Lock /> : <Loader2 className="spin" />) : steps[i] === "warn" ? <AlertTriangle /> : i + 1}</span>
          <span>{s}</span>
        </li>
      ))}
    </ol>
  );
}

const CHIPS = [
  ["Vibrations anormales", "présente des vibrations anormales, que vérifier ?"],
  ["Baisse de débit", "a un débit trop faible, quelles sont les causes possibles ?"],
  ["Échauffement palier", "chauffe au niveau des paliers, que vérifier ?"],
] as const;

export function Ask({ big = false }: { big?: boolean }) {
  const { run, busy, machine, scoped, setScoped, photo } = useApp();
  const [q, setQ] = useState("");
  const send = (text: string) => { if (busy || photo?.reading) return; run(text); setQ(""); };
  return (
    <div className={`ask ${big ? "big" : ""}`}>
      {!big && <img src={robot} alt="" className="robot" />}
      <div className="ask-main">
        <form onSubmit={(e) => { e.preventDefault(); if (q.trim().length > 2) send(q); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={1000} placeholder="Décrivez votre symptôme, panne ou question..." aria-label="Votre question" />
          <button className="send" disabled={busy || q.trim().length < 3} aria-label="Envoyer">{busy ? <Loader2 className="spin" /> : <Send />}</button>
        </form>
        <div className="chips">
          {machine && (scoped
            ? <button className="chip on" onClick={() => setScoped(false)} title="Retirer la machine : chercher dans tous les manuels">{machine.equipment_id} <X /></button>
            : <button className="chip" onClick={() => setScoped(true)}>+ {machine.equipment_id}</button>)}
          {CHIPS.map(([label, text]) => (
            <button key={label} className="chip" disabled={busy || !machine} onClick={() => send(`La ${machine!.equipment_id} ${text}`)}>{label}</button>
          ))}
        </div>
      </div>
    </div>
  );
}

export function Result({ turn }: { turn?: Turn }) {
  const { open, busy, last } = useApp();
  if (!turn) return <p className="empty">Posez une question ou choisissez un symptôme : la réponse des manuels s'affiche ici, avec ses pages.</p>;
  const a = turn.reply?.answer, waiting = busy && turn.id === last?.id && !turn.reply;
  const cites = a?.citations ?? [];
  const sources = cites.length ? cites.map((c) => ({ ...c, quote: c.quote as string | undefined, note: "Page citée" }))
    : (turn.passages ?? []).slice(0, 3).map((p) => ({ ...p, quote: undefined as string | undefined, note: "Passage trouvé" }));
  const first = sources[0];
  return (
    <div className="result">
      <div className="answer">
        <p className="asked">{turn.question}</p>
        {turn.error && <p className="alert"><AlertTriangle /> {turn.error}</p>}
        {waiting && <p className="wait"><Loader2 className="spin" /> {turn.passages ? "Pages trouvées. Rédaction de la réponse, environ 30 secondes..." : "Recherche dans les manuels..."}</p>}
        {a && <>
          <h3 className={a.status}>{a.status === "answered" ? "Réponse des manuels" : a.status === "needs_clarification" ? "Précision nécessaire" : "Information non trouvée"}</h3>
          {a.answer && <p>{a.answer}</p>}
          {cites.map((c) => c.quote && <blockquote key={c.element_id + c.quote}>{c.quote} <button className="link" onClick={() => open(c)}>p. {c.page}</button></blockquote>)}
          {a.clarification_question && <p>{a.clarification_question}</p>}
          {!!a.photo?.candidates.length && a.photo.identified_by === "aucun" && <p className="soft">Aspect proche, à confirmer : {a.photo.candidates.join(", ")}</p>}
          <ul className="checks">
            {a.answer?.trim().endsWith(":") && <li className="warn"><AlertTriangle /> Réponse incomplète : lisez la suite sur la page citée.</li>}
            {a.status === "answered" && <li><CircleCheck /> Vérifier la page citée avant d'intervenir.</li>}
            {[...a.uncertainties, ...(turn.reply?.notes ?? [])].map((n) => <li key={n} className="warn"><AlertTriangle /> {n}</li>)}
          </ul>
          {a.trace.total_s != null && <p className="soft">Rédigé en {Math.round(a.trace.total_s)} s par {a.trace.model}</p>}
        </>}
      </div>
      {first && <button className="thumb" onClick={() => open(first)} aria-label={`Ouvrir ${first.titre}, page ${first.page}`}>
        <Shot path={`/documents/${first.document_id}/pages/${first.page}`} alt="" /><b>p. {first.page}</b></button>}
      {!!sources.length && <div className="cited">
        <h3><BookOpen /> {cites.length ? "Documents cités" : "Passages trouvés"}</h3>
        {sources.map((s, i) => (
          <button key={s.element_id + i} className={i ? "" : "on"} onClick={() => open(s)}>
            <FileText /><span><b>{s.titre}</b><small>p. {s.page} : {s.note}</small></span><ExternalLink />
          </button>
        ))}
      </div>}
    </div>
  );
}

export function Drop({ children, className = "" }: { children?: ReactNode; className?: string }) {
  const { addPhoto, busy } = useApp();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const take = (f?: File) => { if (f && !busy) addPhoto(f); };
  return (
    <div className={`drop ${over ? "over" : ""} ${className}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}>
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} />
      {children}
      <button className="pick" disabled={busy} onClick={() => input.current?.click()}><Upload /> {children ? "Changer" : "Glissez une photo de plaque ou cliquez"}</button>
    </div>
  );
}

export function Scan() {
  const { photo, addPhoto, busy } = useApp();
  if (!photo) return <Drop className="void" />;
  const plate = photo.plate;
  return (
    <div className="scan">
      <Drop><div className={`frame ${photo.reading ? "reading" : ""}`}><img src={photo.url} alt="Photo envoyée" /></div></Drop>
      <div className="holo">
        <h3>{photo.reading ? <><Loader2 className="spin" /> Lecture de la plaque...</> : plate?.fields.length ? <><CircleCheck /> Informations extraites</> : <><ScanLine /> Résultat de la lecture</>}</h3>
        {plate?.fields.map((f, i) => <p key={f.label} style={{ animationDelay: `${i * 0.12}s` }}><span>{f.label}</span><b>{f.value}</b></p>)}
        {plate && !plate.fields.length && <p className="soft">{plate.text ? "Texte lu, mais aucun champ de plaque reconnu." : "Aucun texte lisible sur cette photo."}</p>}
        {plate && <p className="soft">{plate.equipment_ids.length ? `Machine reconnue : ${plate.equipment_ids.join(", ")}` : "Machine non identifiée : choisissez-la dans la liste."}</p>}
        {photo.error && <p className="alert"><AlertTriangle /> {photo.error}</p>}
        <button className="link" disabled={busy} onClick={() => addPhoto(null)}><Trash2 /> Retirer la photo</button>
      </div>
    </div>
  );
}

export function Timeline({ limit = 10, all = false }: { limit?: number; all?: boolean }) {
  const { records, machine, parc } = useApp();
  const list = (all ? parc : machine ? [machine] : []).flatMap((e) => (records[e.equipment_id]?.history ?? []).map((h) => ({ ...h, eq: e.equipment_id })))
    .sort((a, b) => b.date.localeCompare(a.date)).slice(0, limit);
  if (!list.length) return <p className="empty">Aucune intervention enregistrée.</p>;
  return <ol className="timeline">{list.map((h) => <li key={h.eq + h.date + h.description}><time>{day(h.date)}</time>{all && <b>{h.eq}</b>}<span>{h.description}</span><CircleCheck aria-label="Terminé" /></li>)}</ol>;
}

export function TicketForm() {
  const { last, decide, deciding, busy, run, machine, setPage } = useApp();
  const [problem, setProblem] = useState("");
  const draft = last?.reply?.draft, done = last?.reply?.message;
  if (draft) return (
    <div className="ticket">
      <div className="draft"><label>Équipement et titre<output>{draft.equipment_id} | {draft.title}</output></label>
      <label>Description (proposition)<output className="long">{draft.description}</output></label></div>
      <p className="human"><Lock /> Validation par un humain requise <i className="switch" aria-hidden /></p>
      <div className="row">
        <button className="ghost" disabled={deciding} onClick={() => decide(false)}><X /> Refuser</button>
        <button className="primary" disabled={deciding} onClick={() => decide(true)}>{deciding ? <Loader2 className="spin" /> : <Check />} Approuver</button>
      </div>
    </div>
  );
  return (
    <form className="ticket" onSubmit={(e) => { e.preventDefault(); run(`Crée un ticket pour ${machine!.equipment_id} : ${problem.trim()}`); setProblem(""); }}>
      {done && <p className={last?.reply?.ticket ? "success" : "soft"} role="status">{last?.reply?.ticket && <CircleCheck />} {done} {last?.reply?.ticket && <button type="button" className="link" onClick={() => setPage("tickets")}>Voir</button>}</p>}
      <label className="grow">Problème constaté sur {machine?.equipment_id ?? "la machine"}
        <textarea value={problem} onChange={(e) => setProblem(e.target.value)} maxLength={300} placeholder="Exemple : fuite sur la garniture mécanique" /></label>
      <p className="human"><Lock /> Validation par un humain requise <i className="switch" aria-hidden /></p>
      <button className="primary" disabled={busy || !machine || problem.trim().length < 4}>{busy ? <Loader2 className="spin" /> : <TicketIcon />} Préparer le brouillon</button>
    </form>
  );
}

export function Viewer() {
  const { viewer, setViewer } = useApp();
  const box = useRef<HTMLDialogElement>(null);
  const [page, setPageNo] = useState(1), [pages, setPages] = useState(0);
  useEffect(() => { if (viewer) { setPageNo(viewer.page); setPages(0); if (!box.current?.open) box.current?.showModal(); } }, [viewer]);
  const path = viewer ? `/documents/${viewer.document_id}/pages/${page}` : "";
  useEffect(() => { let on = true; if (path) image(path).then((i) => on && setPages(i.pages), () => {}); return () => { on = false; }; }, [path]);
  if (!viewer) return null;
  const move = (n: number) => setPageNo((p) => Math.max(1, pages ? Math.min(pages, p + n) : p));
  return (
    <dialog ref={box} className="viewer" onClose={() => setViewer(null)} onClick={(e) => e.target === box.current && box.current?.close()}
      onKeyDown={(e) => { if (e.key === "ArrowLeft") move(-1); if (e.key === "ArrowRight") move(1); }}>
      <header>
        <h2>{viewer.titre}</h2>
        <button onClick={() => move(-1)} disabled={page <= 1} aria-label="Page précédente"><ChevronLeft /></button>
        <span>Page {page}{pages ? ` sur ${pages}` : ""}</span>
        <button onClick={() => move(1)} disabled={!pages || page >= pages} aria-label="Page suivante"><ChevronRight /></button>
        <button onClick={() => box.current?.close()} aria-label="Fermer"><X /></button>
      </header>
      {viewer.quote && page === viewer.page && <blockquote>{viewer.quote}</blockquote>}
      <div className="sheet"><Shot path={path} alt={`${viewer.titre}, page ${page}`} /></div>
    </dialog>
  );
}

