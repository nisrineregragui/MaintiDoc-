import os

import httpx
import streamlit as st

API = os.environ.get("MAINTIDOC_API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="MaintiDoc", page_icon="🔧", layout="wide")


def call(method: str, path: str, timeout: int = 120, **kw) -> httpx.Response | None:
    token = st.session_state.get("token")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        r = httpx.request(method, API + path, headers=headers, timeout=timeout, **kw)
    except httpx.HTTPError:
        st.error("L'API ne répond pas. Vérifiez qu'elle est démarrée.")
        return None
    if r.status_code == 401 and token:
        st.session_state.clear()
        st.rerun()
    if r.is_error:
        detail = r.json().get("detail") if "json" in r.headers.get("content-type", "") else None
        st.error(detail if isinstance(detail, str) else "La demande a échoué.")
        return None
    return r


st.title("MaintiDoc")
if "token" not in st.session_state:
    with st.form("login"):
        st.write("Connectez-vous avec un compte de démonstration.")
        user = st.selectbox("Compte", ["alice", "karim", "sara"],
                            format_func={"alice": "alice (pompes)", "karim": "karim (compresseurs)", "sara": "sara (responsable)"}.get)
        password = st.text_input("Mot de passe", type="password")
        if st.form_submit_button("Se connecter") and (r := call("POST", "/login", json={"username": user, "password": password})):
            st.session_state.update(token=r.json()["access_token"], user=user, docs=None)
            st.rerun()
    st.stop()

if not st.session_state.get("docs"):
    r = call("GET", "/documents")
    st.session_state.docs = r.json() if r else []
    r = call("GET", "/equipment")
    st.session_state.parc = {e["equipment_id"]: e for e in r.json()} if r else {}

with st.sidebar:
    st.write(f"Compte : **{st.session_state.user}**")
    st.write(f"{len(st.session_state.docs)} documents accessibles")
    if st.button("Se déconnecter"):
        st.session_state.clear()
        st.rerun()
    if st.button("Lier Discord") and (r := call("POST", "/chat/code")):
        st.info(f"Dans Discord, dans les {r.json()['minutes']} minutes : /start code: {r.json()['code']}")
    st.caption("Aide documentaire. Elle ne remplace ni les consignes de sécurité ni un technicien habilité.")

parc = st.session_state.get("parc", {})
with st.form("ask"):
    question = st.text_area("Votre question", placeholder="Exemple : la POMPE-01 fait un bruit anormal, que vérifier ?", max_chars=1000)
    eq = st.selectbox("Équipement du parc (facultatif)", [None, *parc],
                      format_func=lambda e: f"{e} : {parc[e]['nom']}, {parc[e]['site']}" if e else "Non précisé")
    photo = st.file_uploader("Photo de l'équipement ou de sa plaque (facultatif)", type=["jpg", "jpeg", "png", "webp"])
    ask_col, see_col, _ = st.columns([1, 2, 4])
    asked = ask_col.form_submit_button("Demander", type="primary")
    described = see_col.form_submit_button("Décrire la photo")
    if described and not photo:
        st.warning("Ajoutez d'abord une photo.")
    elif described:
        with st.spinner("Le modèle de vision regarde la photo, 1 à 2 minutes..."):
            r = call("POST", "/describe-photo", timeout=260, files={"photo": (photo.name, photo.getvalue())})
        st.session_state.update(seen=r.json() if r else None, reply=None)
    if asked and question.strip():
        st.session_state.seen = None
        with st.spinner("Recherche dans les documents, environ 30 secondes..."):
            if photo:
                form = {"question": question} | ({"equipment_id": eq} if eq else {})
                r = call("POST", "/agent/ask-photo", data=form, files={"photo": (photo.name, photo.getvalue())})
            else:
                r = call("POST", "/agent/ask", json={"question": question, "equipment_id": eq})
        st.session_state.reply = r.json() if r else None

if vu := st.session_state.get("seen"):
    st.subheader("Ce que montre la photo")
    st.warning(vu["warning"])
    st.text(vu["objet"])  # st.text : un texte lu dans l'image ne peut pas devenir un lien ou une mise en forme
    for titre, cle in (("Observations", "observations"), ("Anomalies visibles possibles", "anomalies"), ("Non confirmé par l'image", "incertitudes")):
        if vu[cle]:
            st.write(f"**{titre}**")
            st.text("\n".join(f"• {x}" for x in vu[cle]))
    st.caption(f"Durée : {vu['trace']['total_s']} s, modèle {vu['trace']['model']}")

reply = st.session_state.get("reply")
if reply:
    res = reply["answer"]
    if (seen := res.get("photo")) and seen["identified_by"] == "plaque":
        st.success("Équipement lu sur la photo : " + ", ".join(seen["candidates"]))
    if res["status"] == "answered":
        st.markdown(res["answer"])
    elif res["status"] == "needs_clarification":
        st.info(res["clarification_question"])
        st.markdown(res["answer"])
        if seen and seen["candidates"]:
            st.write("Équipements d'aspect proche, à confirmer : " + ", ".join(seen["candidates"]))
    else:
        st.warning(res["answer"])
    for note in res["uncertainties"]:
        st.caption(f"À vérifier : {note}")
    if res["citations"]:
        st.subheader("Sources")
    for i, c in enumerate(res["citations"]):
        with st.expander(f"{c['titre']}, page {c['page']} du PDF", expanded=i == 0):
            st.markdown(f"> {c['quote']}")
            if st.toggle("Afficher la page", key=f"p{i}_{c['element_id']}") and (img := call("GET", f"/documents/{c['document_id']}/pages/{c['page']}")):
                st.image(img.content)
    if res.get("figures"):
        st.subheader("Figures proches")
        for col, f in zip(st.columns(len(res["figures"])), res["figures"]):
            if img := call("GET", f"/figures/{f['element_id']}"):
                col.image(img.content, caption=f"{f['caption'][:90] or f['modele']} ({f['titre']}, page {f['page']})")
    for note in reply["notes"]:
        st.warning(note)
    if reply["history"] or reply["open_tickets"]:
        st.subheader(f"Maintenance de {reply['equipment_id']}")
        for h in reply["history"]:
            st.write(f"{h['date']} : {h['description']}")
        for o in reply["open_tickets"]:
            st.write(f"Ticket ouvert n° {o['id']} : {o['title']}")
    if d := reply.get("draft"):
        st.subheader("Brouillon de ticket")
        st.text(f"Équipement : {d['equipment_id']}\nTitre : {d['title']}\n\n{d['description']}")
        st.caption("Rien n'est créé sans votre approbation de ce contenu exact.")
        yes, no, _ = st.columns([1, 1, 4])
        approved = True if yes.button("Approuver", type="primary") else False if no.button("Annuler") else None
        if approved is not None and (r := call("POST", f"/agent/{reply['thread_id']}/decision", json={"approved": approved, "digest": d["digest"]})):
            st.session_state.reply = r.json()
            st.rerun()
    if reply["message"]:
        (st.success if reply["ticket"] else st.info)(reply["message"])
    if res["trace"]:
        st.caption(f"Durée : {res['trace']['total_s']} s, modèle {res['trace']['model']}")
