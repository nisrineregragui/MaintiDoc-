import os

import httpx
import streamlit as st

API = os.environ.get("MAINTIDOC_API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="MaintiDoc", page_icon="🔧", layout="wide")


def call(method: str, path: str, **kw) -> httpx.Response | None:
    token = st.session_state.get("token")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        r = httpx.request(method, API + path, headers=headers, timeout=120, **kw)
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

with st.sidebar:
    st.write(f"Compte : **{st.session_state.user}**")
    st.write(f"{len(st.session_state.docs)} documents accessibles")
    if st.button("Se déconnecter"):
        st.session_state.clear()
        st.rerun()
    st.caption("Aide documentaire. Elle ne remplace ni les consignes de sécurité ni un technicien habilité.")

labels = {None: "Tous les documents accessibles"} | {d["document_id"]: f"{d['fabricant']} {d['modele']} : {d['titre']}" for d in st.session_state.docs}
with st.form("ask"):
    question = st.text_area("Votre question", placeholder="Exemple : la pompe Wilo Atmos GIGA-NHT ne débite pas, que vérifier ?", max_chars=1000)
    doc_id = st.selectbox("Équipement ou document", list(labels), format_func=labels.get)
    if st.form_submit_button("Demander", type="primary") and question.strip():
        with st.spinner("Recherche dans les documents..."):
            r = call("POST", "/ask", json={"question": question, "document_id": doc_id})
        st.session_state.result = r.json() if r else None

if res := st.session_state.get("result"):
    if res["status"] == "answered":
        st.markdown(res["answer"])
    elif res["status"] == "needs_clarification":
        st.info(res["clarification_question"])
        st.markdown(res["answer"])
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
    st.caption(f"Durée : {res['trace']['total_s']} s, modèle {res['trace']['model']}")
