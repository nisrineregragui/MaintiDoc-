import { AlertTriangle, BookOpen, Bot, Camera, Check, CircleCheck, Cpu, FileText, History, LayoutGrid, Link, Loader2, Lock, Search, ShieldCheck, Target, Ticket as TicketIcon, Users, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError, post, type Passage } from "./api";
import { ACCOUNT, GROUPS } from "./labels";
import { Ask, day, KINDS, Panel, Result, Scan, Shot, Stepper, TicketForm, Timeline } from "./parts";
import { useApp } from "./store";

const message = (e: unknown) => (e instanceof ApiError ? e.message : "Une erreur est survenue.");

export function AssistantPage() {
  const { turns } = useApp();
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns]);
  return (
    <div className="split">
      <Panel icon={Bot} title="Mission guidée" className="chat">
        <Stepper />
        <div className="log" aria-live="polite">
          {!turns.length && <p className="empty">Glissez une photo de plaque ou décrivez le problème. MaintiDoc identifie la machine, cherche dans ses manuels, puis prépare un ticket que vous validez.</p>}
          {turns.map((t) => <article key={t.id}>{t.machine && <span className="tag">{t.machine}</span>}<Result turn={t} /></article>)}
          <div ref={end} />
        </div>
        <Ask big />
      </Panel>
      <div className="col">
        <Panel icon={Camera} title="Photo de la machine"><Scan /></Panel>
        <Panel icon={TicketIcon} title="Validation humaine" className="grow"><TicketForm /></Panel>
      </div>
    </div>
  );
}

export function SearchPage() {
  const { docs, open } = useApp();
  const [q, setQ] = useState(""), [doc, setDoc] = useState(""), [rows, setRows] = useState<Passage[] | null>(null), [wait, setWait] = useState(false), [error, setError] = useState("");
  async function find() {
    setWait(true); setError("");
    try { setRows(await post<Passage[]>("/search", { question: q.trim(), document_id: doc || null })); } catch (e) { setError(message(e)); } finally { setWait(false); }
  }
  return (
    <Panel icon={Search} title="Recherche dans les manuels" extra={`${docs.length} documents accessibles`}>
      <form className="searchbar" onSubmit={(e) => { e.preventDefault(); find(); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={1000} placeholder="Exemple : renouvellement de la graisse" aria-label="Recherche" />
        <select value={doc} onChange={(e) => setDoc(e.target.value)} aria-label="Manuel"><option value="">Tous les manuels</option>{docs.map((d) => <option key={d.document_id} value={d.document_id}>{d.titre}</option>)}</select>
        <button className="primary" disabled={wait || q.trim().length < 3}>{wait ? <Loader2 className="spin" /> : <Search />} Chercher</button>
      </form>
      {error && <p className="alert" role="alert"><AlertTriangle /> {error}</p>}
      {rows && !rows.length && <p className="empty">Aucun passage trouvé.</p>}
      <div className="hits">{rows?.map((r) => (
        <article key={r.element_id}>
          <button className="thumb" onClick={() => open(r)} aria-label={`Ouvrir ${r.titre}, page ${r.page}`}><Shot path={`/documents/${r.document_id}/pages/${r.page}`} alt="" /><b>p. {r.page}</b></button>
          <div><h3>{r.titre}</h3><small>{r.fabricant} {r.modele}, page {r.page}</small><p>{r.text.slice(0, 480)}{r.text.length > 480 && "..."}</p><button className="link" onClick={() => open(r)}><BookOpen /> Ouvrir la page {r.page}</button></div>
        </article>))}</div>
    </Panel>
  );
}

export function VisionPage() {
  const { photo, describe } = useApp();
  const v = photo?.vision;
  return (
    <div className="split even">
      <Panel icon={Camera} title="Lecture de la plaque (OCR)"><Scan />{photo?.plate?.text && <><h3 className="sub">Texte lu sur la photo</h3><pre>{photo.plate.text}</pre></>}</Panel>
      <Panel icon={Cpu} title="Description par Qwen2.5-VL">
        <p className="soft">Le modèle de vision décrit la photo en 1 à 2 minutes. Il se trompe souvent : sa description ne sert ni à identifier la machine, ni à créer un ticket.</p>
        <button className="primary" disabled={!photo || photo.describing} onClick={describe}>{photo?.describing ? <><Loader2 className="spin" /> Analyse en cours...</> : <><Camera /> Décrire la photo</>}</button>
        {v && <div className="described">
          <p className="alert"><AlertTriangle /> {v.warning}</p><p>{v.objet}</p>
          {([["Observations", v.observations], ["Anomalies visibles possibles", v.anomalies], ["Non confirmé par l'image", v.incertitudes]] as const).map(([t, l]) => !!l.length && <div key={t}><h3 className="sub">{t}</h3><ul>{l.map((x) => <li key={x}>{x}</li>)}</ul></div>)}
          <p className="soft">{v.trace.model}, {Math.round(v.trace.total_s)} s</p>
        </div>}
      </Panel>
    </div>
  );
}

export const HistoryPage = () => <Panel icon={History} title="Toutes les interventions" extra={<span className="tag">Données fictives</span>}><Timeline all limit={50} /></Panel>;

export function MachinesPage() {
  const { parc, docs, select, setPage, open, records } = useApp();
  return (
    <>
      <Panel icon={LayoutGrid} title="Parc de machines" extra={<span className="tag">Parc fictif, manuels réels</span>}>
        <div className="cards">{parc.map((e) => <article key={e.equipment_id}>
          <div className="hologram small"><Shot path={`/figures/${e.figure}`} alt={`Figure du manuel : ${e.nom}`} /></div>
          <h3>{e.equipment_id}</h3><p>{e.nom}</p><small>{KINDS[e.type]}, {e.site}. {records[e.equipment_id]?.tickets.length ?? 0} ticket ouvert</small>
          <div className="row"><button className="ghost" onClick={() => { const d = docs.find((x) => x.document_id === e.document_id); open({ document_id: e.document_id, titre: d?.titre ?? e.nom, page: 1 }); }}><BookOpen /> Manuel</button>
            <button className="primary" onClick={() => { select(e.equipment_id); setPage("dashboard"); }}>Choisir</button></div>
        </article>)}</div>
      </Panel>
      <Panel icon={FileText} title={`Bibliothèque : ${docs.length} documents`}><div className="library">{docs.map((d) => <button key={d.document_id} onClick={() => open({ document_id: d.document_id, titre: d.titre, page: 1 })}><FileText /><span><b>{d.titre}</b><small>{d.fabricant}, {d.modele}</small></span></button>)}</div></Panel>
    </>
  );
}

export function TicketsPage() {
  const { tickets } = useApp();
  return (
    <div className="split">
      <Panel icon={TicketIcon} title={`Tickets ouverts : ${tickets.length}`} extra={<span className="tag">Données fictives</span>}>
        {!tickets.length && <p className="empty">Aucun ticket ouvert.</p>}
        <div className="tickets">{tickets.map((t) => <article key={t.id}><h3>n° {t.id} : {t.title}</h3><small>{t.equipment_id}, créé par {t.created_by} le {day(t.created_at)}</small><p>{t.description}</p></article>)}</div>
      </Panel>
      <Panel icon={ShieldCheck} title="Validation humaine"><TicketForm /></Panel>
    </div>
  );
}

export function RolesPage() {
  const { overview, user } = useApp();
  const yes = <Check className="yes" aria-label="Oui" />, no = <X className="no" aria-label="Non" />;
  return (
    <Panel icon={Users} title="Utilisateurs et rôles" extra="Lecture seule">
      <div className="scroll"><table><thead><tr><th>Compte</th><th>Rôle</th><th>Manuels pompes</th><th>Manuels compresseurs</th><th>Tickets de son domaine</th></tr></thead>
        <tbody>{overview?.roles.map((r) => { const boss = r.groups.includes("responsables"); return <tr key={r.username} className={r.username === user ? "on" : ""}><td>{r.username}</td><td>{GROUPS[r.groups[0]]}</td><td>{boss || r.groups.includes("tech_pompes") ? yes : no}</td><td>{boss || r.groups.includes("tech_compresseurs") ? yes : no}</td><td>{yes}</td></tr>; })}</tbody></table></div>
      <p className="soft"><Lock /> Les droits sont vérifiés par le serveur à chaque demande. {ACCOUNT[user] !== "responsables" && "Seul un responsable voit tous les comptes."}</p>
    </Panel>
  );
}

const CATS: Record<string, string> = { image: "Images", mcp: "Outils et agent", acces_approbation: "Droits et approbation", injection: "Questions pièges", texte: "Questions techniques", absent: "Information absente" };

export function SettingsPage() {
  const { overview, logout } = useApp();
  const [code, setCode] = useState(""), [error, setError] = useState("");
  return (
    <div className="split even">
      <Panel icon={Target} title="Évaluation : 150 scénarios">
        <div className="bars">{Object.entries(overview?.scenarios ?? {}).map(([k, v]) => <div key={k}><span>{CATS[k] ?? k}</span><i><u style={{ width: `${(100 * v.reussis) / v.total}%` }} /></i><b>{v.reussis}/{v.total}</b></div>)}</div>
        <p className="soft">Notés par un script indulgent. Les réponses techniques restent à vérifier sur la page citée.</p>
      </Panel>
      <div className="col">
        <Panel icon={Cpu} title="Modèles utilisés"><dl>{Object.entries(overview?.modeles ?? {}).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></Panel>
        <Panel icon={Link} title="Discord">
          <p>Reliez votre compte pour utiliser les commandes MaintiDoc dans Discord.</p>
          <button className="ghost" onClick={() => post<{ code: string; minutes: number }>("/chat/code", {}).then((r) => { setError(""); setCode(`Dans Discord, avant ${r.minutes} minutes : /start code: ${r.code}`); }, (e) => setError(message(e)))}><Link /> Obtenir un code</button>
          {code && <p className="success"><CircleCheck /> {code}</p>}{error && <p className="alert">{error}</p>}
        </Panel>
        <button className="ghost" onClick={logout}>Se déconnecter</button>
      </div>
    </div>
  );
}
