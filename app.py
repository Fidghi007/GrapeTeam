from pathlib import Path
import streamlit as st

from analyzer import analyze_case, load_case_files

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"

st.set_page_config(
    page_title="Dorm-to-Flat Assistant — 5-GrapeTeam",
    page_icon="🏠",
    layout="wide",
)

st.markdown(
    """
    <style>
    .snap-card {
        background-color: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 10px;
        padding: 12px 14px;
        min-height: 92px;
        height: 100%;
    }
    .snap-label {
        font-size: 0.85rem;
        opacity: 0.78;
        margin-bottom: 6px;
        line-height: 1.25;
        overflow-wrap: anywhere;
    }
    .snap-value {
        font-size: 1.05rem;
        font-weight: 600;
        line-height: 1.35;
        white-space: normal;
        word-break: break-word;
        overflow-wrap: anywhere;
    }
    .snap-num {
        font-size: 1.5rem;
        font-weight: 700;
        line-height: 1.2;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_snap_card(label: str, value: str, is_number: bool = False) -> None:
    """Renders a metric card that wraps text cleanly without '...' truncation at any zoom."""
    val_class = "snap-num" if is_number else "snap-value"
    safe_label = str(label or "").replace("<", "&lt;").replace(">", "&gt;")
    safe_value = str(value or "").replace("<", "&lt;").replace(">", "&gt;")
    st.markdown(
        f"""
        <div class="snap-card">
            <div class="snap-label">{safe_label}</div>
            <div class="{val_class}">{safe_value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _is_dorm_only_item(item: str) -> bool:
    """Filters out items that belong solely to the student's dorm rather than the landlord."""
    low = item.lower()
    dorm_keywords = ["internát", "internátn", "ubytovacie oddelenie", "depozit z internátu"]
    landlord_keywords = ["byt", "prenajímateľ", "nájomn", "zmluv", "obhliadk", "kauc"]
    return any(k in low for k in dorm_keywords) and not any(k in low for k in landlord_keywords)


st.title("🏠 Dorm-to-Flat Assistant — 5-GrapeTeam")
st.markdown(
    "Pomáha študentovi na Slovensku pri sťahovaní z internátu zhrnúť podmienky prenájmu, "
    "odchytiť chýbajúce alebo nejasné údaje a pripraviť návrh na kontrolu človekom."
)

with st.expander("ℹ️ Prehľad scenára, pravidiel a mock/simulovaných častí"):
    st.markdown(
        """
        - **Kto a kedy:** študent na Slovensku po obdržaní termínu vysťahovania z internátu a prvých podmienok prenájmu.
        - **Čo je reálne:** čítanie vstupných textov, volanie PERUN LLM so zákazom domýšľania údajov a bezpečný záložný režim (*fallback*) pri chybe alebo neúplných dátach.
        - **Čo je mock / simulácia:** syntetické texty v priečinku `data/`, metriky v *Hassle Receipt* (`[estimated]` / `[simulated]`) a simulované potvrdenie prípravy správy (bez reálneho odoslania).
        - **Kontrola človekom:** prototyp neposkytuje právne poradenstvo; všetky výstupy sú len **Draft** na overenie používateľom.
        """
    )

st.divider()
st.header("1. Vyberte scenár a skontrolujte podklady")

scenario_choice = st.radio(
    "Režim vstupných dát:",
    options=[
        "Bežný scenár (normal_case) — základné údaje + nejasné energie/výpoveď",
        "Neúplný scenár (missing_data_case) — chýbajú kľúčové údaje o cene, kaucii a termínoch",
    ],
    horizontal=True,
)

case_key = "normal_case" if "normal_case" in scenario_choice else "missing_data_case"
case_folder = DATA_DIR / case_key
files_data = load_case_files(case_folder)

col_f1, col_f2, col_f3 = st.columns(3)
with col_f1:
    st.markdown("**📄 Oznámenie z internátu** (`dorm_notice.txt`)")
    dorm_text = st.text_area(
        "dorm_notice_editor",
        value=files_data["dorm_notice.txt"],
        height=145,
        label_visibility="collapsed",
    )
with col_f2:
    st.markdown("**💬 Podmienky / správy** (`rental_terms.txt`)")
    terms_text = st.text_area(
        "rental_terms_editor",
        value=files_data["rental_terms.txt"],
        height=145,
        label_visibility="collapsed",
    )
with col_f3:
    st.markdown("**📝 Poznámky študenta** (`student_notes.txt`)")
    notes_text = st.text_area(
        "student_notes_editor",
        value=files_data["student_notes.txt"],
        height=145,
        label_visibility="collapsed",
    )


def build_dynamic_draft(base_draft: str, selected_items: list[str]) -> str:
    """Prispôsobí návrh správy aktuálne zaškrtnutým bodom z kontrolného zoznamu."""
    filtered_items = [item for item in selected_items if not _is_dorm_only_item(item)]
    if not filtered_items:
        return (
            "Ahoj / dobrý deň, ponuka na byt ma veľmi zaujala a podmienky znejú super. "
            "Veľmi rád by som sa s vami dohodol na obhliadke bytu a osobnom stretnutí, "
            "aby sme si všetko v pokoji prešli. Kedy by vám to prosím vyhovovalo? Ďakujem!"
        )

    bullets = "\n".join(f"- {item}" for item in filtered_items)
    intro = (
        "Dobrý deň, ďakujem za ponuku na byt — veľmi ma zaujala! "
        "Pred podpisom zmluvy by som si s vami rád overil tieto vybrané body:"
    )
    outro = (
        "Zároveň by som sa veľmi rád dohodol na obhliadke bytu a osobnom stretnutí. "
        "Kedy by sa vám to prosím hodilo? Ďakujem!"
    )
    return f"{intro}\n\n{bullets}\n\n{outro}"


run_clicked = st.button("🚀 Analyzovať podklady a pripraviť DRAFT", type="primary", use_container_width=True)

if run_clicked:
    temp_dir = DATA_DIR / "_current_run"
    temp_dir.mkdir(parents=True, exist_ok=True)
    (temp_dir / "dorm_notice.txt").write_text(dorm_text, encoding="utf-8")
    (temp_dir / "rental_terms.txt").write_text(terms_text, encoding="utf-8")
    (temp_dir / "student_notes.txt").write_text(notes_text, encoding="utf-8")

    with st.spinner("Analyzujem podklady a hľadám nejasnosti..."):
        analysis = analyze_case(temp_dir)
        st.session_state["analysis_result"] = analysis
        st.session_state["simulation_confirmed"] = False
        st.session_state["simulation_warning"] = ""
        run_id = st.session_state.get("run_counter", 0) + 1
        st.session_state["run_counter"] = run_id
        st.session_state["active_run_id"] = run_id
        st.session_state["editable_draft_text"] = analysis.get("draft_message", "")
        st.session_state["last_checked_signature"] = None

result = st.session_state.get("analysis_result")

if result:
    run_id = st.session_state.get("active_run_id", 0)

    st.divider()
    st.header("2. Prehľad faktov, nejasností a návrh na kontrolu (DRAFT)")

    st.warning(f"**STATUS: DRAFT — Vyžaduje kontrolu človekom:** {result['human_review_note']}")

    if result.get("summary"):
        st.info(f"**Zhrnutie situácie:** {result['summary']}")

    snap = result.get("quick_snapshot") or {}
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_snap_card("Nájomné", snap.get("rent", "Neuvedené"))
    with m2:
        render_snap_card("Kaucia", snap.get("deposit", "Neuvedené"))
    with m3:
        render_snap_card("Kľúčové dátumy", snap.get("dates", "Neuvedené"))
    with m4:
        render_snap_card("Nejasné / chýbajúce body", str(snap.get("unclear_count", 0)), is_number=True)

    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("✅ Zistené fakty z podkladov")
        facts = result.get("found_facts") or []
        if facts:
            for item in facts:
                st.markdown(f"- {item}")
        else:
            st.caption("V podkladoch neboli potvrdené žiadne jednoznačné fakty.")

    with c2:
        st.subheader("⚠️ Chýbajúce alebo nejasné údaje")
        missing = result.get("missing_or_unclear") or []
        if missing:
            for item in missing:
                st.markdown(f"- ❗ {item}")
        else:
            st.caption("Žiadne chýbajúce alebo nejasné body neboli označené.")

    st.divider()
    st.header("3. Kontrola človekom a príprava návrhu správy")

    raw_checklist = result.get("checklist") or []
    checklist = [item for item in raw_checklist if not _is_dorm_only_item(item)]
    st.subheader("☑️ Kontrolný zoznam pred podpisom zmluvy")
    st.caption(
        "Zaškrtnite alebo zrušte zaškrtnutie bodov týkajúcich sa bytu a zmluvy — návrh správy nižšie "
        "sa automaticky prispôsobí vybraným bodom."
    )

    selected_items: list[str] = []
    checked_indices: list[int] = []
    for idx, point in enumerate(checklist, start=1):
        is_checked = st.checkbox(
            f"{idx}. {point}",
            key=f"check_run_{run_id}_{idx}",
        )
        if is_checked:
            selected_items.append(point)
            checked_indices.append(idx)

    current_signature = tuple(checked_indices)
    if st.session_state.get("last_checked_signature") != current_signature:
        st.session_state["last_checked_signature"] = current_signature
        if current_signature:
            st.session_state["editable_draft_text"] = build_dynamic_draft(
                result.get("draft_message", ""),
                selected_items,
            )
        elif st.session_state.get("draft_was_synced_once"):
            st.session_state["editable_draft_text"] = result.get("draft_message", "")
        if current_signature:
            st.session_state["draft_was_synced_once"] = True

    st.subheader("✉️ Návrh správy pre prenajímateľa (DRAFT)")
    editable_draft = st.text_area(
        "Text sa aktualizuje podľa zaškrtnutých bodov a môžete ho ďalej upraviť ručne:",
        key="editable_draft_text",
        height=170,
    )

    if st.button("✅ Potvrdiť kontrolu človekom (simulácia)"):
        if checklist and len(selected_items) < len(checklist):
            st.session_state["simulation_warning"] = (
                f"Označili ste {len(selected_items)} z {len(checklist)} bodov kontrolného zoznamu. "
                "Návrh je uložený v simulácii, ale niektoré body ešte nie sú odškrtnuté."
            )
        else:
            st.session_state["simulation_warning"] = ""
        st.session_state["simulation_confirmed"] = True

    if st.session_state.get("simulation_warning"):
        st.warning(st.session_state["simulation_warning"])

    if st.session_state.get("simulation_confirmed"):
        st.success(
            "SIMULÁCIA DOKONČENÁ: Návrh prešiel kontrolou používateľa a je pripravený na ručné skopírovanie "
            "(skutočná správa ani e-mail sa z aplikácie neodosielajú)."
        )
        st.code(editable_draft, language="text")

st.divider()
st.header("4. Hassle Receipt — Porovnanie pred a po")
st.caption("Každý údaj má označený pôvod: [estimated] = odhad pred nasadením, [simulated] = simulovaný/odhadovaný stav s prototypom.")

st.table(
    [
        {
            "Oblasť": "Postup krok za krokom",
            "Pred (ručne)": "Otvoriť internát → nájsť termín → čítať správy → hľadať energie/kauciu → písať otázky [estimated]",
            "Po (s prototypom)": "Načítať scenár → skontrolovať zvýraznené nejasnosti a upraviť DRAFT [simulated]",
        },
        {
            "Oblasť": "Počet manuálnych krokov",
            "Pred (ručne)": "6 krokov [estimated]",
            "Po (s prototypom)": "2 kroky [simulated]",
        },
        {
            "Oblasť": "Aktívny čas človeka",
            "Pred (ručne)": "~12 minút [estimated]",
            "Po (s prototypom)": "~3 minúty vrátane kontroly [simulated]",
        },
        {
            "Oblasť": "Kontrola človekom a neistota",
            "Pred (ručne)": "Riziko prehliadnutia údajov v zhone [estimated]",
            "Po (s prototypom)": "Jasné označenie chýbajúcich údajov + kontrola pred potvrdením [simulated]",
        },
    ]
)