from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import urlparse
import urllib.request
from bs4 import BeautifulSoup
import streamlit as st

from analyzer import analyze_case, load_case_files

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

try:
    import docx
except Exception:
    docx = None

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
NO_SCENARIO_OPTION = "Bez scenára (vlastné údaje / odkaz / súbor)"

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
    .info-box {
        background-color: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 10px;
        padding: 10px 14px;
        font-size: 0.92rem;
        line-height: 1.45;
        white-space: normal;
        word-break: break-word;
        overflow-wrap: anywhere;
        margin-top: 4px;
        margin-bottom: 12px;
    }
    .draft-box {
        background-color: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 10px;
        padding: 14px 16px;
        font-size: 0.96rem;
        line-height: 1.55;
        white-space: pre-wrap;
        word-break: break-word;
        overflow-wrap: anywhere;
        margin-top: 6px;
        margin-bottom: 10px;
    }
    .comp-table {
        width: 100%;
        border-collapse: collapse;
        margin-top: 8px;
        margin-bottom: 16px;
    }
    .comp-table th, .comp-table td {
        border: 1px solid rgba(255, 255, 255, 0.16);
        padding: 10px 12px;
        text-align: left;
        vertical-align: top;
        white-space: normal;
        word-break: break-word;
        overflow-wrap: anywhere;
        line-height: 1.4;
    }
    .comp-table th {
        background-color: rgba(255, 255, 255, 0.06);
        font-weight: 600;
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


def render_info_box(text: str) -> None:
    """Renders a bordered box with full text wrapping so captions/notes never clip or scroll."""
    safe_text = str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    st.markdown(f'<div class="info-box">{safe_text}</div>', unsafe_allow_html=True)


def render_draft_box(text: str) -> None:
    """Renders a wrapped, full-visibility box for draft messages without horizontal scrolling."""
    safe_text = str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    st.markdown(f'<div class="draft-box">{safe_text}</div>', unsafe_allow_html=True)


def render_wrapped_table(headers: list[str], rows: list[list[str]]) -> None:
    """Renders an HTML table where every cell wraps cleanly without clipping."""
    th_html = "".join(
        f"<th>{str(h).replace('<', '&lt;').replace('>', '&gt;')}</th>" for h in headers
    )
    tr_html = []
    for row in rows:
        tds = "".join(
            f"<td>{str(cell).replace('<', '&lt;').replace('>', '&gt;')}</td>" for cell in row
        )
        tr_html.append(f"<tr>{tds}</tr>")
    st.markdown(
        f'<table class="comp-table"><thead><tr>{th_html}</tr></thead><tbody>{"".join(tr_html)}</tbody></table>',
        unsafe_allow_html=True,
    )


def _clean_extracted_text(raw: str, max_chars: int = 25000) -> str:
    """Normalizes whitespace and bounds length for prompt safety."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (raw or "").splitlines()]
    cleaned = "\n".join(ln for ln in lines if ln)
    if len(cleaned) > max_chars:
        return cleaned[:max_chars] + "\n...[text skrátený pre dĺžku vstupu]..."
    return cleaned


def extract_text_from_uploaded_file(uploaded_file) -> tuple[str, str]:
    """Extracts text from .txt, .md, .pdf, or .docx files."""
    if uploaded_file is None:
        return "", ""
    name = (uploaded_file.name or "").lower()
    data = uploaded_file.getvalue()

    if name.endswith((".txt", ".md", ".csv")):
        for enc in ("utf-8", "cp1250", "latin-1"):
            try:
                txt = _clean_extracted_text(data.decode(enc))
                return txt, f"Načítaný súbor: {uploaded_file.name}"
            except UnicodeDecodeError:
                continue
        return "", f"Nepodarilo sa dekódovať súbor {uploaded_file.name}."

    if name.endswith(".pdf"):
        if PdfReader is None:
            return "", "Pre čítanie PDF nainštalujte balík 'pypdf' (pip install pypdf)."
        try:
            reader = PdfReader(BytesIO(data))
            pages = [(page.extract_text() or "") for page in reader.pages]
            txt = _clean_extracted_text("\n".join(pages))
            if not txt:
                return "", f"PDF {uploaded_file.name} neobsahuje extrahovateľný text (môže ísť o sken)."
            return txt, f"Načítané PDF: {uploaded_file.name} ({len(reader.pages)} strán)"
        except Exception as exc:
            return "", f"Chyba pri čítaní PDF {uploaded_file.name}: {exc}"

    if name.endswith(".docx"):
        if docx is None:
            return "", "Pre čítanie DOCX nainštalujte balík 'python-docx' (pip install python-docx)."
        try:
            doc = docx.Document(BytesIO(data))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for tbl in doc.tables:
                for row in tbl.rows:
                    row_vals = [c.text.strip() for c in row.cells if c.text.strip()]
                    if row_vals:
                        parts.append(" | ".join(row_vals))
            txt = _clean_extracted_text("\n".join(parts))
            if not txt:
                return "", f"Súbor {uploaded_file.name} je prázdny."
            return txt, f"Načítaný DOCX: {uploaded_file.name}"
        except Exception as exc:
            return "", f"Chyba pri čítaní DOCX {uploaded_file.name}: {exc}"

    return "", "Nepodporovaný formát súboru. Použite .txt, .md, .pdf alebo .docx."


def fetch_text_from_listing_url(url: str) -> tuple[str, str]:
    """Fetches and extracts readable listing text from a public rental listing URL."""
    clean_url = (url or "").strip()
    if not clean_url:
        return "", "Zadajte platnú URL adresu inzerátu."

    parsed = urlparse(clean_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return "", "URL musí začínať na http:// alebo https://."

    try:
        req = urllib.request.Request(
            clean_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "sk-SK,sk;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw_bytes = resp.read()
            content_type = (resp.headers.get("Content-Type") or "").lower()

        if "application/pdf" in content_type or clean_url.lower().endswith(".pdf"):
            if PdfReader is None:
                return "", "Odkaz vedie na PDF; nainštalujte 'pypdf' na jeho spracovanie."
            reader = PdfReader(BytesIO(raw_bytes))
            txt = _clean_extracted_text("\n".join((p.extract_text() or "") for p in reader.pages))
            return (txt, f"Načítané PDF z URL: {clean_url}") if txt else ("", "PDF z URL neobsahuje text.")

        html = raw_bytes.decode("utf-8", errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "footer", "header", "nav"]):
            tag.decompose()

        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        body_text = soup.get_text(separator="\n")
        combined = f"Inzerát ({clean_url})\n{title}\n\n{body_text}" if title else f"Inzerát ({clean_url})\n\n{body_text}"
        txt = _clean_extracted_text(combined)
        if len(txt) < 40:
            return "", (
                "Zo stránky sa podarilo vytiahnuť príliš málo textu (portál môže blokovať automatické načítanie "
                "alebo vyžaduje JS). Skopírujte text inzerátu priamo do textového poľa."
            )
        return txt, f"Načítaný text z inzerátu: {clean_url}"
    except Exception as exc:
        return "", f"Nepodarilo sa načítať odkaz ({exc}). Môžete vložiť text inzerátu ručne."


def render_source_input(
    slot_key: str,
    label: str,
    initial_text: str = "",
    height: int = 145,
) -> str:
    """Renders text input, rental listing URL importer, or contract file uploader for a source slot."""
    st.markdown(f"**{label}**")
    state_text_key = f"{slot_key}_text"
    state_status_key = f"{slot_key}_status"

    if state_text_key not in st.session_state:
        st.session_state[state_text_key] = initial_text
    if state_status_key not in st.session_state:
        st.session_state[state_status_key] = ""

    mode = st.radio(
        f"Spôsob zadania ({slot_key}):",
        options=["✍️ Text", "🔗 Odkaz na inzerát", "📎 Súbor zmluvy"],
        horizontal=True,
        key=f"{slot_key}_mode",
        label_visibility="collapsed",
    )

    if mode == "🔗 Odkaz na inzerát":
        url_val = st.text_input(
            f"URL inzerátu ({slot_key})",
            placeholder="https://...",
            key=f"{slot_key}_url_input",
            label_visibility="collapsed",
        )
        if st.button("🌐 Načítať text z odkazu", key=f"{slot_key}_fetch_btn", use_container_width=True):
            with st.spinner("Načítavam text z odkazu..."):
                extracted, status_msg = fetch_text_from_listing_url(url_val)
            st.session_state[state_status_key] = status_msg
            if extracted:
                st.session_state[state_text_key] = extracted

    elif mode == "📎 Súbor zmluvy":
        uploaded = st.file_uploader(
            f"Nahrajte zmluvu alebo podmienky ({slot_key})",
            type=["txt", "md", "pdf", "docx"],
            key=f"{slot_key}_file_uploader",
            label_visibility="collapsed",
        )
        if uploaded is not None:
            file_sig = f"{uploaded.name}:{len(uploaded.getvalue())}"
            if st.session_state.get(f"{slot_key}_last_file_sig") != file_sig:
                extracted, status_msg = extract_text_from_uploaded_file(uploaded)
                st.session_state[f"{slot_key}_last_file_sig"] = file_sig
                st.session_state[state_status_key] = status_msg
                if extracted:
                    st.session_state[state_text_key] = extracted

    if st.session_state.get(state_status_key):
        st.caption(st.session_state[state_status_key])

    return st.text_area(
        f"{slot_key}_editor",
        key=state_text_key,
        height=height,
        label_visibility="collapsed",
    )


def _is_dorm_only_item(item: str) -> bool:
    """Filters out items that belong solely to the student's dorm rather than the landlord."""
    low = item.lower()
    dorm_keywords = ["internát", "internátn", "ubytovacie oddelenie", "depozit z internátu"]
    landlord_keywords = ["byt", "prenajímateľ", "nájomn", "zmluv", "obhliadk", "kauc"]
    return any(k in low for k in dorm_keywords) and not any(k in low for k in landlord_keywords)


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


def build_export_report(result: dict, checklist: list[str], selected_items: list[str], draft_text: str) -> str:
    """Vygeneruje čistý .txt report na stiahnutie pre študenta."""
    snap = result.get("quick_snapshot") or {}
    audit = result.get("risk_audit") or {}
    lines = [
        "====================================================",
        "DORM-TO-FLAT ASSISTANT (5-GrapeTeam) — PREHĽAD A DRAFT",
        f"Vygenerované: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        "UPOZORNENIE: Ide o pracovný návrh (DRAFT) na kontrolu človekom.",
        "====================================================",
        "",
        "1. RÝCHLY PREHĽAD PODMIENOK",
        f"- Nájomné: {snap.get('rent', 'Neuvedené')}",
        f"- Kaucia: {snap.get('deposit', 'Neuvedené')}",
        f"- Kľúčové dátumy: {snap.get('dates', 'Neuvedené')}",
        f"- Počet nejasných / chýbajúcich bodov: {snap.get('unclear_count', 0)}",
        "",
        "2. AUDIT ROZPOČTU, DÁTUMOV A ČERVENÝCH VLAJOK",
        f"- Rozpočet: {audit.get('budget_status', 'Neuvedené')}",
        f"- Presun internát -> byt: {audit.get('date_gap_status', 'Neuvedené')}",
        "- Červené vlajky:",
    ]
    for rf in audit.get("red_flags") or ["Žiadne kritické varovania"]:
        lines.append(f"  * {rf}")

    lines.extend(["", "3. ZISTENÉ FAKTY"])
    for f in result.get("found_facts") or ["Žiadne"]:
        lines.append(f"- {f}")

    lines.extend(["", "4. CHÝBAJÚCE ALEBO NEJASNÉ ÚDAJE"])
    for m in result.get("missing_or_unclear") or ["Žiadne"]:
        lines.append(f"- {m}")

    lines.extend(["", "5. KONTROLNÝ ZOZNAM PRED PODPISOM ZMLUVY"])
    for idx, item in enumerate(checklist, start=1):
        mark = "[x]" if item in selected_items else "[ ]"
        lines.append(f"{idx}. {mark} {item}")

    lines.extend([
        "",
        "6. NÁVRH SPRÁVY PRE PRENAJÍMATEĽA (DRAFT)",
        "----------------------------------------------------",
        draft_text.strip(),
        "----------------------------------------------------",
    ])
    return "\n".join(lines)


st.title("🏠 Dorm-to-Flat Assistant — 5-GrapeTeam")
render_info_box(
    "Pomáha študentovi na Slovensku pri sťahovaní z internátu zhrnúť podmienky prenájmu, "
    "odchytiť chýbajúce alebo nejasné údaje, porovnať ponuky a pripraviť návrh na kontrolu človekom. "
    "Podmienky prenájmu aj byty A/B môžete zadať ako text, odkaz na inzerát alebo súbor zmluvy (.txt, .md, .pdf, .docx)."
)

with st.expander("ℹ️ Prehľad scenára, architektúry dôvery a mock/simulovaných častí"):
    st.markdown(
        """
- **Kto a kedy:** študent na Slovensku po obdržaní termínu vysťahovania z internátu a prvých podmienok prenájmu.
- **Tok spracovania:** `Vstupné texty / odkaz / zmluva` → `Deterministický audit (rozpočet, dátumy, červené vlajky)` → `PERUN LLM (štruktúrovanie bez domýšľania)` → `Kontrola človekom a úprava DRAFT` → `Export / simulácia`.
- **Čo je reálne:** načítanie textu, odkazov alebo súborov (.txt, .md, .pdf, .docx), kontrola dátumov a rozpočtu, volanie PERUN LLM, bezpečný *fallback* a export `.txt` prehľadu.
- **Čo je mock / simulácia:** syntetické texty v priečinku `data/`, metriky v *Hassle Receipt* (`[estimated]` / `[simulated]`) a simulované potvrdenie prípravy správy (bez reálneho odoslania).
- **Kontrola človekom:** prototyp neposkytuje právne poradenstvo; všetky výstupy sú len **Draft** na overenie používateľom.
        """
    )

tab_single, tab_compare = st.tabs([
    "📋 Analýza bytu + Audit rizík + DRAFT",
    "⚖️ Porovnanie dvoch bytov (Byt A vs. Byt B)",
])

with tab_single:
    st.header("1. Vyberte scenár a skontrolujte podklady")

    scenario_options = [
        NO_SCENARIO_OPTION,
        "Bežný scenár (normal_case) — základné údaje + nejasné energie/výpoveď",
        "Neúplný scenár (missing_data_case) — chýbajú kľúčové údaje o cene, kaucii a termínoch",
    ]

    if "single_scenario_radio" not in st.session_state:
        st.session_state["single_scenario_radio"] = NO_SCENARIO_OPTION
    if "last_applied_scenario" not in st.session_state:
        st.session_state["last_applied_scenario"] = NO_SCENARIO_OPTION
    if "dorm_notice_editor" not in st.session_state:
        st.session_state["dorm_notice_editor"] = ""
    if "single_terms_text" not in st.session_state:
        st.session_state["single_terms_text"] = ""
    if "student_notes_editor" not in st.session_state:
        st.session_state["student_notes_editor"] = ""

    scenario_choice = st.radio(
        "Režim vstupných dát:",
        options=scenario_options,
        key="single_scenario_radio",
        horizontal=True,
    )

    if scenario_choice != st.session_state["last_applied_scenario"]:
        st.session_state["last_applied_scenario"] = scenario_choice
        if "normal_case" in scenario_choice or "missing_data_case" in scenario_choice:
            case_key = "normal_case" if "normal_case" in scenario_choice else "missing_data_case"
            loaded = load_case_files(DATA_DIR / case_key)
            st.session_state["dorm_notice_editor"] = loaded["dorm_notice.txt"]
            st.session_state["single_terms_text"] = loaded["rental_terms.txt"]
            st.session_state["student_notes_editor"] = loaded["student_notes.txt"]
            st.session_state["single_terms_status"] = f"Načítaný predpripravený scenár: {case_key}"
        elif scenario_choice == NO_SCENARIO_OPTION:
            st.session_state["dorm_notice_editor"] = ""
            st.session_state["single_terms_text"] = ""
            st.session_state["student_notes_editor"] = ""
            st.session_state["single_terms_status"] = ""

    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        st.markdown("**📄 Oznámenie z internátu / termín vysťahovania (voliteľné)**")
        dorm_text = st.text_area(
            "dorm_notice_editor",
            key="dorm_notice_editor",
            placeholder="Voliteľné — napr. kedy končí internát alebo aký máte cieľový termín sťahovania...",
            height=145,
            label_visibility="collapsed",
        )
    with col_f2:
        terms_text = render_source_input(
            slot_key="single_terms",
            label="💬 Podmienky / zmluva / inzerát",
            initial_text="",
            height=145,
        )
    with col_f3:
        st.markdown("**📝 Poznámky študenta** (`student_notes.txt`)")
        notes_text = st.text_area(
            "student_notes_editor",
            key="student_notes_editor",
            placeholder="Napr. rozpočet, preferovaný termín nástupu alebo otázky na prenajímateľa...",
            height=145,
            label_visibility="collapsed",
        )

    run_clicked = st.button("🚀 Analyzovať podklady a pripraviť DRAFT", type="primary", use_container_width=True)

    if run_clicked:
        temp_dir = DATA_DIR / "_current_run"
        temp_dir.mkdir(parents=True, exist_ok=True)
        (temp_dir / "dorm_notice.txt").write_text(
            (dorm_text or "").strip() or "Neuvedené (voliteľné pole ponechané prázdne).",
            encoding="utf-8",
        )
        (temp_dir / "rental_terms.txt").write_text(terms_text, encoding="utf-8")
        (temp_dir / "student_notes.txt").write_text(notes_text, encoding="utf-8")

        with st.spinner("Analyzujem podklady, počítam rozpočet/dátumy a hľadám nejasnosti..."):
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
        st.header("2. Prehľad faktov, audit rizík a návrh na kontrolu (DRAFT)")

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
        audit = result.get("risk_audit") or {}
        with st.container(border=True):
            st.subheader("🛡️ Rýchly audit rozpočtu, dátumov a červených vlajok")
            a1, a2 = st.columns(2)
            with a1:
                st.markdown(f"**💶 Kontrola rozpočtu:** {audit.get('budget_status', 'Neuvedené')}")
                st.markdown(f"**📅 Kontrola presunu internát → byt:** {audit.get('date_gap_status', 'Neuvedené')}")
            with a2:
                st.markdown("**🚩 Červené vlajky (na čo si dať pozor):**")
                flags = audit.get("red_flags") or []
                if flags:
                    for fl in flags:
                        st.markdown(f"- {fl}")
                else:
                    st.markdown("- Žiadne kritické červené vlajky neboli odhalené.")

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
        st.header("3. Kontrola človekom, príprava správy a export")

        raw_checklist = result.get("checklist") or []
        checklist = [item for item in raw_checklist if not _is_dorm_only_item(item)]
        st.subheader("☑️ Kontrolný zoznam pred podpisom zmluvy")
        render_info_box(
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

        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            if st.button("✅ Potvrdiť kontrolu človekom (simulácia)", use_container_width=True):
                if checklist and len(selected_items) < len(checklist):
                    st.session_state["simulation_warning"] = (
                        f"Označili ste {len(selected_items)} z {len(checklist)} bodov kontrolného zoznamu. "
                        "Návrh je uložený v simulácii, ale niektoré body ešte nie sú odškrtnuté."
                    )
                else:
                    st.session_state["simulation_warning"] = ""
                st.session_state["simulation_confirmed"] = True

        with btn_col2:
            report_txt = build_export_report(result, checklist, selected_items, editable_draft)
            st.download_button(
                label="📥 Stiahnuť kompletný prehľad a DRAFT (.txt)",
                data=report_txt.encode("utf-8"),
                file_name="dorm_to_flat_draft_report.txt",
                mime="text/plain",
                use_container_width=True,
            )

        if st.session_state.get("simulation_warning"):
            st.warning(st.session_state["simulation_warning"])

        if st.session_state.get("simulation_confirmed"):
            st.success(
                "SIMULÁCIA DOKONČENÁ: Návrh prešiel kontrolou používateľa a je pripravený na ručné skopírovanie "
                "(skutočná správa ani e-mail sa z aplikácie neodosielajú)."
            )
            render_draft_box(editable_draft)

with tab_compare:
    st.header("⚖️ Porovnanie dvoch ponúk prenájmu (Byt A vs. Byt B)")
    render_info_box(
        "Zadajte dve ponuky prenájmu (textom, odkazom na inzerát alebo súborom zmluvy) — systém ich nezávisle "
        "vyhodnotí proti rovnakému oznámeniu z internátu a poznámkam študenta."
    )

    compare_scenario_options = [
        NO_SCENARIO_OPTION,
        "Bežný scenár (normal_case) — základné údaje + nejasné energie/výpoveď",
        "Neúplný scenár (missing_data_case) — chýbajú kľúčové údaje o cene, kaucii a termínoch",
    ]

    if "compare_scenario_radio" not in st.session_state:
        st.session_state["compare_scenario_radio"] = NO_SCENARIO_OPTION
    if "last_applied_compare_scenario" not in st.session_state:
        st.session_state["last_applied_compare_scenario"] = NO_SCENARIO_OPTION
    if "compare_flat_a_text" not in st.session_state:
        st.session_state["compare_flat_a_text"] = ""
    if "compare_flat_b_text" not in st.session_state:
        st.session_state["compare_flat_b_text"] = ""

    compare_scenario_choice = st.radio(
        "Režim vstupných dát pre porovnanie bytov:",
        options=compare_scenario_options,
        key="compare_scenario_radio",
        horizontal=True,
    )

    if compare_scenario_choice != st.session_state["last_applied_compare_scenario"]:
        st.session_state["last_applied_compare_scenario"] = compare_scenario_choice
        if "normal_case" in compare_scenario_choice or "missing_data_case" in compare_scenario_choice:
            case_key = "normal_case" if "normal_case" in compare_scenario_choice else "missing_data_case"
            loaded = load_case_files(DATA_DIR / case_key)
            base_terms = loaded["rental_terms.txt"]
            st.session_state["compare_flat_a_text"] = (
                f"Ponuka A ({case_key}):\n{base_terms}"
            )
            st.session_state["compare_flat_b_text"] = (
                f"Ponuka B (alternatíva k {case_key}):\n"
                "Celkové mesačné nájomné je 540 EUR vrátane fixných energií (440 EUR nájom + 100 EUR energie). "
                "Vratná kaucia 440 EUR, zmluva na 1 rok od 12.06.2027 s výpovednou lehotou 1 mesiac a odovzdávacím protokolom."
            )
            st.session_state["compare_flat_a_status"] = f"Načítaný scenár: {case_key}"
            st.session_state["compare_flat_b_status"] = f"Načítaný scenár: {case_key}"
        elif compare_scenario_choice == NO_SCENARIO_OPTION:
            st.session_state["compare_flat_a_text"] = ""
            st.session_state["compare_flat_b_text"] = ""
            st.session_state["compare_flat_a_status"] = ""
            st.session_state["compare_flat_b_status"] = ""

    comp_dorm = st.text_area(
        "📄 Spoločné oznámenie z internátu / termín sťahovania (voliteľné):",
        value="Ubytovanie na internáte končí 15.06.2027 do 10:00. Vratný depozit 100 EUR.",
        placeholder="Voliteľné — môžete nechať prázdne, ak nepotrebujete porovnávať termín odchodu.",
        height=80,
        key="comp_dorm_text",
    )
    comp_notes = st.text_area(
        "📝 Spoločné požiadavky a rozpočet študenta:",
        value="Rozpočet max 560 EUR mesačne vrátane energií. Nástup ideálne okolo 10.06.2027.",
        height=80,
        key="comp_notes_text",
    )

    ca, cb = st.columns(2)
    with ca:
        st.subheader("🅰️ Byt A")
        flat_a_text = render_source_input(
            slot_key="compare_flat_a",
            label="Podmienky / inzerát / zmluva — Byt A",
            initial_text="",
            height=135,
        )
    with cb:
        st.subheader("🅱️ Byt B")
        flat_b_text = render_source_input(
            slot_key="compare_flat_b",
            label="Podmienky / inzerát / zmluva — Byt B",
            initial_text="",
            height=135,
        )

    if st.button("🔍 Porovnať Byt A vs. Byt B", type="primary", use_container_width=True):
        dir_a = DATA_DIR / "_compare_a"
        dir_b = DATA_DIR / "_compare_b"
        dir_a.mkdir(parents=True, exist_ok=True)
        dir_b.mkdir(parents=True, exist_ok=True)

        safe_comp_dorm = (comp_dorm or "").strip() or "Neuvedené (voliteľné pole ponechané prázdne)."
        (dir_a / "dorm_notice.txt").write_text(safe_comp_dorm, encoding="utf-8")
        (dir_a / "rental_terms.txt").write_text(flat_a_text, encoding="utf-8")
        (dir_a / "student_notes.txt").write_text(comp_notes, encoding="utf-8")

        (dir_b / "dorm_notice.txt").write_text(safe_comp_dorm, encoding="utf-8")
        (dir_b / "rental_terms.txt").write_text(flat_b_text, encoding="utf-8")
        (dir_b / "student_notes.txt").write_text(comp_notes, encoding="utf-8")

        with st.spinner("Porovnávam obe ponuky prenájmu..."):
            st.session_state["compare_res_a"] = analyze_case(dir_a)
            st.session_state["compare_res_b"] = analyze_case(dir_b)

    res_a = st.session_state.get("compare_res_a")
    res_b = st.session_state.get("compare_res_b")

    if res_a and res_b:
        st.divider()
        st.subheader("📊 Výsledok porovnania (DRAFT na rozhodnutie študenta)")

        snap_a = res_a.get("quick_snapshot") or {}
        snap_b = res_b.get("quick_snapshot") or {}
        aud_a = res_a.get("risk_audit") or {}
        aud_b = res_b.get("risk_audit") or {}

        render_wrapped_table(
            headers=["Kritérium", "🅰️ Byt A", "🅱️ Byt B"],
            rows=[
                ["Nájomné", snap_a.get("rent", "Neuvedené"), snap_b.get("rent", "Neuvedené")],
                ["Kaucia", snap_a.get("deposit", "Neuvedené"), snap_b.get("deposit", "Neuvedené")],
                ["Dátumy", snap_a.get("dates", "Neuvedené"), snap_b.get("dates", "Neuvedené")],
                [
                    "Počet nejasných / chýbajúcich bodov",
                    str(snap_a.get("unclear_count", 0)),
                    str(snap_b.get("unclear_count", 0)),
                ],
                ["Kontrola rozpočtu", aud_a.get("budget_status", "Neuvedené"), aud_b.get("budget_status", "Neuvedené")],
                [
                    "Kontrola presunu internát → byt",
                    aud_a.get("date_gap_status", "Neuvedené"),
                    aud_b.get("date_gap_status", "Neuvedené"),
                ],
            ],
        )

        col_ra, col_rb = st.columns(2)
        with col_ra:
            st.markdown("### 🅰️ Byt A — Riziká a otázky")
            for item in res_a.get("missing_or_unclear") or ["Žiadne nejasnosti"]:
                st.markdown(f"- ❗ {item}")
            st.markdown("**Návrh správy pre Byt A (DRAFT):**")
            render_draft_box(res_a.get("draft_message", ""))

        with col_rb:
            st.markdown("### 🅱️ Byt B — Riziká a otázky")
            for item in res_b.get("missing_or_unclear") or ["Žiadne nejasnosti"]:
                st.markdown(f"- ❗ {item}")
            st.markdown("**Návrh správy pre Byt B (DRAFT):**")
            render_draft_box(res_b.get("draft_message", ""))

st.divider()
st.header("4. Hassle Receipt — Porovnanie pred a po")
render_info_box(
    "Každý údaj má označený pôvod: [estimated] = odhad pred nasadením, "
    "[simulated] = simulovaný/odhadovaný stav s prototypom."
)

render_wrapped_table(
    headers=["Oblasť", "Pred (ručne)", "Po (s prototypom)"],
    rows=[
        [
            "Postup krok za krokom",
            "Otvoriť internát → nájsť termín → čítať správy → hľadať energie/kauciu → písať otázky [estimated]",
            "Načítať scenár → skontrolovať audit rizík, upraviť DRAFT a stiahnuť prehľad [simulated]",
        ],
        [
            "Počet manuálnych krokov",
            "6 krokov [estimated]",
            "2 kroky [simulated]",
        ],
        [
            "Aktívny čas človeka",
            "~12 minút [estimated]",
            "~3 minúty vrátane kontroly [simulated]",
        ],
        [
            "Kontrola človekom a neistota",
            "Riziko prehliadnutia údajov v zhone [estimated]",
            "Automatický audit rozpočtu/dátumov + kontrola pred potvrdením [simulated]",
        ],
    ],
)