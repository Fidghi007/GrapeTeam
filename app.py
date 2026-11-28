from pathlib import Path
import streamlit as st

from analyzer import analyze_case, load_case_files

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"

st.set_page_config(page_title="Dorm-to-Flat Assistant (5-GrapeTeam)", layout="wide")

st.title("Dorm-to-Flat Assistant — 5-GrapeTeam")
st.caption(
    "Scenár: študent na Slovensku pri vysťahovaní z internátu si overuje podmienky prenájmu a pripravuje otázky/návrh správy."
)

with st.expander("01. Zmysluplný problém (Meaningful hassle) a rozsah prototypu", expanded=False):
    st.markdown(
        """
        - **Používateľ:** študent na Slovensku.
        - **Spúšťač (trigger):** termín vysťahovania z internátu a prvé podmienky/správy k prenájmu.
        - **Úloha:** zhrnúť údaje z viacerých textov, nájsť chýbajúce/nejasné detaily a pripraviť návrh na kontrolu človekom.
        - **Obmedzenie (Human control):** prototyp neposkytuje právne poradenstvo; všetky výstupy majú status **Draft** a vyžadujú ľudskú kontrolu.
        """
    )

scenario_choice = st.radio(
    "02. Vyberte testovací scenár (vrátane neideálneho prípadu s chýbajúcimi údajmi):",
    options=[
        "Bežný scenár (normal_case)",
        "Neúplný scenár — chýbajúce údaje (missing_data_case)",
    ],
    horizontal=True,
)

case_folder = (
    DATA_DIR / "normal_case"
    if "normal_case" in scenario_choice
    else DATA_DIR / "missing_data_case"
)
files_data = load_case_files(case_folder)

col_f1, col_f2, col_f3 = st.columns(3)
with col_f1:
    st.subheader("Oznámenie z internátu")
    dorm_text = st.text_area("dorm_notice.txt", value=files_data["dorm_notice.txt"], height=140)
with col_f2:
    st.subheader("Podmienky / správy")
    terms_text = st.text_area("rental_terms.txt", value=files_data["rental_terms.txt"], height=140)
with col_f3:
    st.subheader("Poznámky študenta")
    notes_text = st.text_area("student_notes.txt", value=files_data["student_notes.txt"], height=140)

if st.button("Analyzovať a pripraviť návrh (Draft)", type="primary"):
    temp_dir = DATA_DIR / "_current_run"
    temp_dir.mkdir(parents=True, exist_ok=True)
    (temp_dir / "dorm_notice.txt").write_text(dorm_text, encoding="utf-8")
    (temp_dir / "rental_terms.txt").write_text(terms_text, encoding="utf-8")
    (temp_dir / "student_notes.txt").write_text(notes_text, encoding="utf-8")

    with st.spinner("Spracúvam podklady cez PERUN..."):
        st.session_state["analysis_result"] = analyze_case(temp_dir)
        st.session_state["simulation_confirmed"] = False

result = st.session_state.get("analysis_result")

if result:
    st.divider()
    st.warning(f"**DRAFT — Vyžaduje kontrolu človekom:** {result['human_review_note']}")

    if result.get("summary"):
        st.info(result["summary"])

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Nájdené fakty z podkladov")
        facts = result.get("found_facts") or []
        if facts:
            for item in facts:
                st.markdown(f"- {item}")
        else:
            st.write("Žiadne jednoznačné fakty sa nenašli.")

    with c2:
        st.subheader("Chýbajúce alebo nejasné údaje (Non-ideal case)")
        missing = result.get("missing_or_unclear") or []
        if missing:
            for item in missing:
                st.markdown(f"- ⚠️ {item}")
        else:
            st.write("Žiadne chýbajúce body neboli označené.")

    st.subheader("Kontrolný zoznam pred podpisom zmluvy (na overenie človekom)")
    checklist = result.get("checklist") or []
    for idx, point in enumerate(checklist, start=1):
        st.checkbox(f"{idx}. {point}", key=f"check_{idx}")

    st.subheader("Návrh správy pre prenajímateľa (status: DRAFT)")
    editable_draft = st.text_area(
        "Upravte text pred odoslaním (odoslanie je v prototype len simulované):",
        value=result.get("draft_message", ""),
        height=150,
    )

    if st.button("Potvrdiť kontrolu a simulovať prípravu na odoslanie"):
        st.session_state["simulation_confirmed"] = True

    if st.session_state.get("simulation_confirmed"):
        st.success(
            "SIMULÁCIA: Návrh bol skontrolovaný používateľom a označený ako pripravený na ručné odoslanie "
            "(skutočný e-mail ani správa sa z aplikácie neodosielajú)."
        )
        st.code(editable_draft, language="text")

st.divider()
st.subheader("04. Hassle Receipt — Porovnanie pred a po (s označením pôvodu čísel)")
st.table(
    [
        {
            "Metrika": "Počet manuálnych krokov",
            "Pred (ručne)": "6 krokov [estimated]",
            "Po (s prototypom)": "2 kroky [simulated]",
        },
        {
            "Metrika": "Aktívny čas človeka",
            "Pred (ručne)": "~12 minút [estimated]",
            "Po (s prototypom)": "~3 minúty (vrátane kontroly) [simulated]",
        },
        {
            "Metrika": "Opakovaný prepis / odovzdávanie",
            "Pred (ručne)": "3x prepisovanie medzi správami a poznámkami [estimated]",
            "Po (s prototypom)": "1x kontrola a úprava návrhu [simulated]",
        },
        {
            "Metrika": "Kontrola a opravy človekom",
            "Pred (ručne)": "Často až dodatočne [estimated]",
            "Po (s prototypom)": "Vždy pred potvrdením návrhu [simulated]",
        },
    ]
)

with st.expander("Čo je v prototype reálne a čo je mock / simulácia"):
    st.markdown(
        """
        - **Reálne funguje:** čítanie textových súborov, volanie PERUN LLM API so štruktúrovaným výstupom a záložný režim (fallback) pri chybe alebo chýbajúcich údajoch.
        - **Mock / simulácia:** syntetické vstupné texty v priečinku `data/`, odhadované/simulované metriky v tabuľke *Hassle Receipt* a tlačidlo simulovaného potvrdenia návrhu (bez reálneho odoslania správy).
        """
    )