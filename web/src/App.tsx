import { Activity, Bell, Bot, Camera, ChevronDown, CirclePlay, Clock, Droplets, Eye, FileText, Gauge, History, House, LayoutGrid, Loader2, Lock, LogOut,
  MessageSquareMore, Search, Settings, Target, Thermometer, Ticket as TicketIcon, Truck, Users, Waves, Wrench, X, Cog, Wind, type LucideIcon } from "lucide-react";
import { useEffect, useState, type FormEvent, type JSX } from "react";
import { ApiError } from "./api";
import pompe from "./assets/pompe.webp";
import technicien from "./assets/technicien.webp";
import usine from "./assets/usine.webp";
import { AssistantPage, HistoryPage, MachinesPage, RolesPage, SearchPage, SettingsPage, TicketsPage, VisionPage } from "./pages";
import { Ask, KINDS, Panel, Result, Scan, Shot, Stepper, TicketForm, Timeline, Viewer } from "./parts";
import { ACCOUNT, GROUPS } from "./labels";
import { Provider, useApp, type Page } from "./store";

const MENU: [Page, string, LucideIcon][] = [
  ["dashboard", "Dashboard", House], ["assistant", "Assistant IA", MessageSquareMore], ["recherche", "Recherche doc.", Search],
  ["vision", "Analyse d'image (OCR)", Camera], ["interventions", "Interventions", Wrench], ["equipements", "Équipements", LayoutGrid],
  ["tickets", "Tickets", TicketIcon], ["roles", "Utilisateurs & Rôles", Users], ["parametres", "Paramètres", Settings],
];
const TYPE_ICON: Record<string, LucideIcon> = { centrifuge: Droplets, vis: Cog, piston: Wind, mobile: Truck };

const Logo = () => (
  <div className="logo">
    <svg viewBox="0 0 72 58" aria-hidden>
      <path d="M36 6l4 0 2 6 5 2 6-3 5 5-3 6 2 5 6 2v6l-6 2" fill="none" stroke="#ff9a25" strokeWidth="5" strokeLinejoin="round" />
      <path d="M36 6l-2 6-6 2-5-3-5 5 3 6-1 3" fill="none" stroke="#ff9a25" strokeWidth="5" strokeLinejoin="round" />
      <circle cx="40" cy="30" r="8" fill="none" stroke="#ff9a25" strokeWidth="4" />
      <path d="M3 35q12-10 24 1t30 2M8 46q12-9 23 0t24 1" fill="none" stroke="#18e5f2" strokeWidth="5" strokeLinecap="round" />
    </svg>
    <div><strong>MaintiDoc</strong><small>Assistant Intelligent de Maintenance</small></div>
  </div>
);

function Login() {
  const { login } = useApp();
  const [name, setName] = useState("alice"), [password, setPassword] = useState(""), [error, setError] = useState(""), [wait, setWait] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setWait(true); setError("");
    try { await login(name, password); } catch (x) { setError(x instanceof ApiError ? x.message : "Connexion impossible."); setWait(false); }
  }
  return (
    <main className="login" style={{ backgroundImage: `linear-gradient(90deg, #07131bf5 15%, #07131b66), url(${pompe})` }}>
      <form onSubmit={submit}>
        <Logo />
        <h1>Prêt pour une mission ?</h1>
        <fieldset><legend>Compte de démonstration</legend>
          {Object.entries(ACCOUNT).map(([u, g]) => <label key={u} className={name === u ? "on" : ""}><input type="radio" name="compte" checked={name === u} onChange={() => setName(u)} /><b>{u}</b><small>{GROUPS[g]}</small></label>)}
        </fieldset>
        <label>Mot de passe<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        {error && <p className="alert" role="alert">{error}</p>}
        <button className="primary" disabled={wait}>{wait ? <Loader2 className="spin" /> : <CirclePlay />} Entrer</button>
      </form>
    </main>
  );
}

function Hero() {
  const { parc, machine, select } = useApp();
  const [manual, setManual] = useState(false);
  if (!machine) return <section className="hero"><p className="empty">Chargement du parc...</p></section>;
  const drawing = manual || machine.type !== "centrifuge";
  return (
    <section className="hero" aria-label="Équipement sélectionné">
      {drawing ? <div className="hologram" key={machine.figure}><i /><Shot path={`/figures/${machine.figure}`} alt={`Figure du manuel : ${machine.nom}`} /></div>
        : <img className="scene" src={pompe} alt="Illustration d'une pompe centrifuge : garniture mécanique, palier, roue et moteur" />}
      <div className="hero-title"><small>Équipement sélectionné</small><h1>{KINDS[machine.type] ?? machine.nom}</h1><p>{machine.equipment_id} | {machine.site}</p><p className="soft">{machine.nom}</p></div>
      <div className="hero-foot">
        {parc.filter((e) => e.type === machine.type).length > 1 && <div className="chips">{parc.filter((e) => e.type === machine.type).map((e) => (
          <button key={e.equipment_id} className={`chip ${e.equipment_id === machine.equipment_id ? "on" : ""}`} onClick={() => select(e.equipment_id)}>{e.equipment_id}</button>))}</div>}
        {machine.type === "centrifuge" ? <button className="chip" onClick={() => setManual(!manual)}>{manual ? "Voir l'illustration" : "Voir la figure du manuel"}</button> : <small className="soft">Figure du manuel</small>}
      </div>
    </section>
  );
}

const VALUES: Record<string, string[]> = { centrifuge: ["68 °C", "4.2 mm/s", "5.6 bar", "295 m³/h"], vis: ["82 °C", "3.1 mm/s", "7.5 bar", "14 m³/min"], piston: ["74 °C", "5.0 mm/s", "8.0 bar", "0.4 m³/min"], mobile: ["88 °C", "4.6 mm/s", "10.3 bar", "45 m³/min"] };

function Dashboard() {
  const { machine, last, turns, setPage, recent, docs, open, steps } = useApp();
  const list = [...recent, ...docs.filter((d) => d.famille === machine?.famille && !d.modele.includes("(general)")).sort((a, b) => Number(b.document_id === machine?.document_id) - Number(a.document_id === machine?.document_id))
    .map((d) => ({ document_id: d.document_id, titre: d.titre, page: 1 }))].filter((d, i, all) => all.findIndex((x) => x.document_id === d.document_id) === i).slice(0, 3);
  const v = VALUES[machine?.type ?? "centrifuge"];
  return (
    <div className="dash">
      <Hero />
      <div className="right">
        <Panel icon={Bot} title="Assistant MaintiDoc (IA)" className="assistant"><Ask /></Panel>
        {steps.some((s) => s !== "todo") && <Stepper />}
        <Panel icon={FileText} title="Résultat & Documentation" className="resultat" extra={!!turns.length && <button className="link" onClick={() => setPage("assistant")}>Agrandir</button>}><Result turn={last} /></Panel>
      </div>
      <Panel icon={Camera} title="Analyse visuelle (OCR + IA)" className="visuelle" extra={<button className="link" onClick={() => setPage("vision")}>Détails</button>}><Scan /></Panel>
      <Panel icon={History} title="Historique de maintenance" className="historique" extra={<button className="link" onClick={() => setPage("interventions")}>Voir tout →</button>}><Timeline limit={4} /></Panel>
      <Panel icon={TicketIcon} title="Créer un ticket (validation humaine)" className="creer"><TicketForm /></Panel>
      <Panel icon={Activity} title="État de l'équipement" className="etat" extra={<span className="tag">Simulation</span>}>
        <div className="gauges">{([[Thermometer, "Température"], [Activity, "Vibrations"], [Gauge, "Pression"], [Waves, "Débit"]] as [LucideIcon, string][]).map(([I, l], i) => <div key={l}><I /><span>{l}</span><b>{v[i]}</b></div>)}</div>
      </Panel>
      <Panel icon={Clock} title="Documents récents" className="recents">
        {list.map((d) => <div className="docline" key={d.document_id}><FileText /><span><b>{d.titre}</b><small>Page {d.page}</small></span><button onClick={() => open(d)} aria-label={`Ouvrir ${d.titre}`}><Eye /></button></div>)}
      </Panel>
      <RoleChips />
    </div>
  );
}

function RoleChips() {
  const { user } = useApp();
  return <Panel icon={Users} title="Accès & Rôles" className="acces"><div className="chips roles">{Object.entries(GROUPS).map(([g, l]) => <span key={g} className={`chip ${ACCOUNT[user] === g ? "on" : ""}`}>{l}</span>)}</div></Panel>;
}

function Shell() {
  const { user, page, setPage, parc, machine, select, tickets, overview, logout, notice, setNotice, turns } = useApp();
  const [menu, setMenu] = useState(false);
  useEffect(() => { document.querySelector(".content")?.scrollTo(0, 0); }, [page]);
  if (!user) return <Login />;
  const pending = turns.at(-1)?.reply?.awaiting_approval ? 1 : 0;
  const pages: Record<Page, JSX.Element> = { dashboard: <Dashboard />, assistant: <AssistantPage />, recherche: <SearchPage />, vision: <VisionPage />, interventions: <HistoryPage />,
    equipements: <MachinesPage />, tickets: <TicketsPage />, roles: <RolesPage />, parametres: <SettingsPage /> };
  return (
    <div className="shell">
      <aside>
        <Logo />
        <nav aria-label="Menu principal">{MENU.map(([id, label, Icon]) => (
          <button key={id} className={page === id ? "on" : ""} aria-current={page === id ? "page" : undefined} onClick={() => setPage(id)}><Icon /><span>{label}</span>{id === "tickets" && tickets.length > 0 && <em>{tickets.length}</em>}</button>))}</nav>
        <img src={usine} alt="" className="usine" />
      </aside>
      <div className="stage">
        <header className="top">
          <div className="types">{Object.entries(KINDS).map(([type, label]) => {
            const own = parc.find((e) => e.type === type), Icon = TYPE_ICON[type];
            return <button key={type} className={machine?.type === type ? "on" : ""} disabled={!own} title={own ? undefined : "Réservé à un autre groupe"} onClick={() => { select(own!.equipment_id); setPage("dashboard"); }}>{own || !parc.length ? <Icon /> : <Lock />}<span>{label}</span></button>;
          })}</div>
          {!!overview?.total && <button className="score" onClick={() => setPage("parametres")}><Target /><span><b>{overview.reussis}/{overview.total}</b><small>scénarios réussis</small><i><u style={{ width: `${(100 * overview.reussis) / overview.total}%` }} /></i></span></button>}
          <button className="bell" aria-label={pending ? "Un brouillon attend votre validation" : "Aucun brouillon en attente"} onClick={() => setPage("tickets")}><Bell />{pending > 0 && <em />}</button>
          <div className="who">
            <button onClick={() => setMenu(!menu)} aria-expanded={menu}><img src={technicien} alt="" /><span><b>{user}</b><small>{GROUPS[ACCOUNT[user]]}</small></span><ChevronDown /></button>
            {menu && <div className="menu"><button onClick={() => { setMenu(false); logout(); }}><LogOut /> Se déconnecter</button></div>}
          </div>
        </header>
        {notice && <p className="notice" role="alert">{notice}<button onClick={() => setNotice("")} aria-label="Fermer"><X /></button></p>}
        <main className={`content ${page}`}>{pages[page]}</main>
      </div>
      <Viewer />
    </div>
  );
}

export default function App() { return <Provider><Shell /></Provider>; }
