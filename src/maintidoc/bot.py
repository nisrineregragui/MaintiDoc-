"""Bot Discord. Il ne parle qu'à l'API : droits, quotas et approbations restent contrôlés côté serveur.

Toutes les réponses sont privées (visibles par le demandeur seulement), même dans un salon partagé."""
import logging

import discord
import httpx
from discord import app_commands

from .config import get_settings

log = logging.getLogger("maintidoc.bot")
logging.getLogger("httpx").setLevel(logging.WARNING)
s = get_settings()
MAX_PHOTO = 8 * 1024 * 1024
HELP = ("**Commandes**\n`/ask` question sur les manuels\n`/analyze` photo d'un équipement ou de sa plaque\n`/describe` description d'une photo par le modèle de vision (1 à 2 minutes)\n`/history` interventions passées\n"
        "`/tickets` tickets ouverts\n`/create_ticket` préparer un ticket\n`/approve` approuver le brouillon affiché\n`/cancel` annuler\n\n"
        "Aide documentaire : elle ne remplace ni les consignes de sécurité ni un technicien habilité.")
NOT_LINKED = "Compte non lié. Dans l'interface web, cliquez sur « Lier Discord », puis tapez ici `/start` avec le code affiché."


class ApiError(Exception):
    pass


class Core:
    """Logique du bot, sans dépendance à Discord : chaque méthode renvoie le texte à afficher."""

    def __init__(self):
        self.drafts: dict[int, tuple[str, str]] = {}  # utilisateur -> (demande, empreinte du brouillon affiché)

    async def api(self, uid: int, method: str, path: str, **kw):
        bot = {"X-Bot-Secret": s.bot_secret}
        try:
            async with httpx.AsyncClient(base_url=s.api_url, timeout=260) as c:
                if path == "/chat/link":
                    r = await c.request(method, path, headers=bot, **kw)
                else:
                    r = await c.post("/chat/session", json={"chat_id": uid}, headers=bot)
                    if r.status_code == 404:
                        raise ApiError(NOT_LINKED)
                    r.raise_for_status()
                    r = await c.request(method, path, headers={"Authorization": f"Bearer {r.json()['access_token']}"}, **kw)
        except httpx.HTTPError as e:
            raise ApiError("MaintiDoc ne répond pas pour le moment.") from e
        if r.is_error:
            detail = r.json().get("detail") if "json" in r.headers.get("content-type", "") else None
            raise ApiError(detail if isinstance(detail, str) else "La demande a échoué.")
        return r.json()

    async def start(self, uid: int, code: str) -> str:
        r = await self.api(uid, "POST", "/chat/link", json={"chat_id": uid, "code": code})
        return f"Compte lié : {r['username']}.\n\n{HELP}"

    def _show(self, uid: int, reply: dict) -> str:
        self.drafts.pop(uid, None)
        if d := reply.get("draft"):
            self.drafts[uid] = (reply["thread_id"], d["digest"])
        return render(reply)

    async def ask(self, uid: int, question: str, equipment: str | None = None) -> str:
        body = {"question": question, "equipment_id": equipment.upper() if equipment else None}
        return self._show(uid, await self.api(uid, "POST", "/agent/ask", json=body))

    async def analyze(self, uid: int, question: str, data: bytes) -> str:
        return self._show(uid, await self.api(uid, "POST", "/agent/ask-photo", data={"question": question}, files={"photo": ("photo.jpg", data)}))

    async def describe(self, uid: int, data: bytes) -> str:
        d = await self.api(uid, "POST", "/describe-photo", files={"photo": ("photo.jpg", data)})
        parts = [d["warning"], d["objet"]]
        parts += [f"{t} :\n" + "\n".join(f"- {x}" for x in d[k]) for t, k in
                  (("Observations", "observations"), ("Anomalies visibles possibles", "anomalies"), ("Non confirmé", "incertitudes")) if d[k]]
        return "\n\n".join(parts)

    async def create_ticket(self, uid: int, equipment: str, problem: str) -> str:
        return await self.ask(uid, f"Crée un ticket : {problem}", equipment)

    async def records(self, uid: int, kind: str, equipment: str) -> str:
        items = await self.api(uid, "GET", f"/equipment/{equipment.upper()}/{kind}")
        if kind == "history":
            return "\n".join(f"{i['date']} : {i['description']}" for i in items) or "Aucune intervention."
        return "\n".join(f"n° {i['id']} : {i['title']}" for i in items) or "Aucun ticket ouvert."

    async def decide(self, uid: int, approved: bool, thread: str | None = None) -> str:
        """thread : demande liée au bouton cliqué ; un ancien bouton ne peut pas approuver un autre brouillon."""
        current, digest = self.drafts.get(uid, (None, None))
        if not current or (thread and thread != current):
            return "Aucun brouillon en attente. Refaites la demande."
        reply = await self.api(uid, "POST", f"/agent/{current}/decision", json={"approved": approved, "digest": digest})
        self.drafts.pop(uid, None)
        return reply["message"]


def render(reply: dict) -> str:
    a = reply["answer"]
    parts = [a["answer"], a.get("clarification_question") or ""]
    if (seen := a.get("photo")) and seen["candidates"] and seen["identified_by"] == "aucun":
        parts.append("Aspect proche, à confirmer : " + ", ".join(seen["candidates"]))
    parts += [f"Source : {c['titre']}, page {c['page']}\n« {c['quote'][:200]} »" for c in a["citations"]]
    parts += [f"À vérifier : {n}" for n in a["uncertainties"] + reply["notes"]]
    if reply["history"]:
        h = reply["history"][0]
        parts.append(f"Dernière intervention : {h['date']}, {h['description']}")
    if d := reply.get("draft"):
        parts.append(f"BROUILLON DE TICKET\nÉquipement : {d['equipment_id']}\nTitre : {d['title']}\n{d['description']}\n\nRien n'est créé sans votre accord.")
    parts.append(reply["message"])
    return "\n\n".join(p for p in parts if p) or "Aucun résultat."


def split(text: str, size: int = 1900) -> list[str]:
    """Discord limite un message à 2000 caractères."""
    return [text[i:i + size] for i in range(0, len(text), size)]


class Decision(discord.ui.View):
    def __init__(self, core: Core, thread: str):
        super().__init__(timeout=s.approval_minutes * 60)
        self.core, self.thread = core, thread

    async def _run(self, it: discord.Interaction, approved: bool) -> None:
        await it.response.defer(ephemeral=True, thinking=True)
        await answer(it, self.core, self.core.decide(it.user.id, approved, self.thread))
        self.stop()

    @discord.ui.button(label="Approuver", style=discord.ButtonStyle.success)
    async def yes(self, it: discord.Interaction, _: discord.ui.Button):
        await self._run(it, True)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def no(self, it: discord.Interaction, _: discord.ui.Button):
        await self._run(it, False)


async def answer(it: discord.Interaction, core: Core, work, buttons: bool = False) -> None:
    try:
        text = await work
    except ApiError as e:
        text, buttons = str(e), False
    except Exception as e:  # le détail reste dans le journal, sans contenu de la question
        log.error("echec_bot type=%s", type(e).__name__)
        text, buttons = "La demande a échoué.", False
    chunks = split(text)
    for i, chunk in enumerate(chunks):
        kw = {}
        if buttons and i == len(chunks) - 1 and it.user.id in core.drafts:
            kw["view"] = Decision(core, core.drafts[it.user.id][0])
        # Aucune mention ni aperçu de lien ne peut venir d'un document.
        await it.followup.send(chunk, ephemeral=True, allowed_mentions=discord.AllowedMentions.none(), suppress_embeds=True, **kw)


def build() -> discord.Client:
    client = discord.Client(intents=discord.Intents.none() | discord.Intents(guilds=True))  # ne lit pas les messages des salons
    tree, core = app_commands.CommandTree(client), Core()

    async def reply(it: discord.Interaction, work, buttons: bool = False) -> None:
        await it.response.defer(ephemeral=True, thinking=True)
        await answer(it, core, work, buttons)

    @tree.command(name="start", description="Lier votre compte MaintiDoc")
    @app_commands.describe(code="Code affiché dans l'interface web")
    async def start(it: discord.Interaction, code: str):
        await reply(it, core.start(it.user.id, code))

    @tree.command(name="ask", description="Poser une question sur les manuels")
    @app_commands.describe(question="Votre question", equipement="Par exemple POMPE-01 (facultatif)")
    async def ask(it: discord.Interaction, question: app_commands.Range[str, 3, 1000], equipement: str | None = None):
        await reply(it, core.ask(it.user.id, question, equipement), buttons=True)

    @tree.command(name="analyze", description="Analyser la photo d'un équipement ou de sa plaque")
    @app_commands.describe(photo="Photo JPEG, PNG ou WebP", question="Votre question")
    async def analyze(it: discord.Interaction, photo: discord.Attachment, question: app_commands.Range[str, 3, 1000]):
        async def work() -> str:
            if photo.size > MAX_PHOTO:
                raise ApiError("Image trop lourde (8 Mo au maximum).")
            return await core.analyze(it.user.id, question, await photo.read())
        await reply(it, work(), buttons=True)

    @tree.command(name="describe", description="Décrire une photo avec le modèle de vision (1 à 2 minutes)")
    async def describe(it: discord.Interaction, photo: discord.Attachment):
        async def work() -> str:
            if photo.size > MAX_PHOTO:
                raise ApiError("Image trop lourde (8 Mo au maximum).")
            return await core.describe(it.user.id, await photo.read())
        await reply(it, work())

    @tree.command(name="history", description="Interventions passées sur un équipement")
    async def history(it: discord.Interaction, equipement: str):
        await reply(it, core.records(it.user.id, "history", equipement))

    @tree.command(name="tickets", description="Tickets ouverts sur un équipement")
    async def tickets(it: discord.Interaction, equipement: str):
        await reply(it, core.records(it.user.id, "tickets", equipement))

    @tree.command(name="create_ticket", description="Préparer un ticket, sans le créer")
    async def create_ticket(it: discord.Interaction, equipement: str, probleme: app_commands.Range[str, 3, 900]):
        await reply(it, core.create_ticket(it.user.id, equipement, probleme), buttons=True)

    @tree.command(name="approve", description="Approuver le brouillon affiché")
    async def approve(it: discord.Interaction):
        await reply(it, core.decide(it.user.id, True))

    @tree.command(name="cancel", description="Annuler le brouillon affiché")
    async def cancel(it: discord.Interaction):
        await reply(it, core.decide(it.user.id, False))

    @client.event
    async def on_ready():
        for guild in client.guilds:  # commandes visibles tout de suite dans les serveurs du bot
            tree.copy_global_to(guild=guild)
            await tree.sync(guild=guild)
        log.info("bot_pret serveurs=%d", len(client.guilds))

    @client.event
    async def on_guild_join(guild: discord.Guild):
        tree.copy_global_to(guild=guild)
        await tree.sync(guild=guild)

    client.tree = tree
    return client


if __name__ == "__main__":
    if not s.discord_token:
        raise SystemExit("MAINTIDOC_DISCORD_TOKEN manque dans .env (clé du portail développeur Discord).")
    build().run(s.discord_token, log_level=logging.INFO, root_logger=True)
