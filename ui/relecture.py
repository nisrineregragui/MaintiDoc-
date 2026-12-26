"""Relecture des exemples du reranker. Lancer : streamlit run ui/relecture.py"""
import csv
from pathlib import Path

import streamlit as st

FILE = Path(__file__).resolve().parents[1] / "data" / "reranker" / "a_verifier.csv"
st.set_page_config(page_title="Relecture MaintiDoc", layout="centered")


def load() -> list[dict]:
    with FILE.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def save(key: tuple[str, str], value: str, who: str) -> None:
    rows = load()  # relu à chaque fois : plusieurs personnes peuvent travailler l'une après l'autre
    for r in rows:
        if (r["id"], r["element_id"]) == key:
            r["verifie"], r["relecteur"] = value, who
    tmp = FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(FILE)


if not FILE.exists():
    st.info("Les exemples ne sont pas encore prêts.")
    st.stop()
rows = load()
done = sum(bool(r["verifie"]) for r in rows)
st.title("Relecture des exemples")
st.progress(done / len(rows), f"{done} sur {len(rows)} relus")
who = st.text_input("Vos initiales", max_chars=8)
parts = st.selectbox("Partie à relire", ["Tout", "1 sur 3", "2 sur 3", "3 sur 3"])
if not who.strip():
    st.stop()
if parts != "Tout":
    k = int(parts[0]) - 1
    rows = rows[k * len(rows) // 3:(k + 1) * len(rows) // 3]
todo = next((r for r in rows if not r["verifie"]), None)
if todo is None:
    st.success("Tout est relu dans cette partie, merci !")
    st.stop()
st.subheader(todo["question"])
st.caption(f"{todo['modele']}, page {todo['page']}")
st.text(todo["passage"])
st.write("**Ce passage répond-il à la question ?**")
for col, (label, value) in zip(st.columns(3), [("Oui", "1"), ("Non", "0"), ("À jeter (question mauvaise)", "x")]):
    if col.button(label, use_container_width=True):
        save((todo["id"], todo["element_id"]), value, who.strip())
        st.rerun()
