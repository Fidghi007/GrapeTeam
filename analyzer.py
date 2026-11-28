import json
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

from prompt import SYSTEM_PROMPT, build_user_prompt

load_dotenv()


def load_case_files(case_dir: Path) -> dict[str, str]:
    """Načíta tri vstupné textové súbory z priečinka scenára."""
    filenames = ["dorm_notice.txt", "rental_terms.txt", "student_notes.txt"]
    result: dict[str, str] = {}
    for name in filenames:
        file_path = case_dir / name
        if file_path.exists():
            result[name] = file_path.read_text(encoding="utf-8")
        else:
            result[name] = ""
    return result


def _extract_json(text: str) -> dict:
    """Bezpečne vytiahne JSON objekt z odpovede modelu (aj keby pridal ```json blok)."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def build_quick_snapshot(parsed: dict, missing_or_unclear: list[str]) -> dict:
    """Pripraví stručné karty prehľadu pre používateľa a porotu."""
    raw_snap = parsed.get("quick_snapshot") if isinstance(parsed.get("quick_snapshot"), dict) else {}
    return {
        "rent": str(raw_snap.get("rent") or "Neuvedené").strip(),
        "deposit": str(raw_snap.get("deposit") or "Neuvedené").strip(),
        "dates": str(raw_snap.get("dates") or "Neuvedené").strip(),
        "unclear_count": len(missing_or_unclear),
    }


def _fallback_result(reason: str, dorm_notice: str, rental_terms: str, student_notes: str) -> dict:
    """Bezpečný záložný výstup (fallback) pri chýbajúcich dátach alebo chybe API."""
    missing = []
    if not rental_terms.strip():
        missing.append("Chýbajú podmienky prenájmu alebo správa od prenajímateľa.")
    if "energie" not in rental_terms.lower():
        missing.append("Nie je jasné, či a koľko sa platí za energie (elektrina, plyn, voda, internet).")
    if "kaucia" not in rental_terms.lower():
        missing.append("Nie je uvedená výška kaucie ani podmienky jej vrátenia.")
    if not missing:
        missing.append("Niektoré údaje nie sú v podkladoch jednoznačne potvrdené.")

    return {
        "summary": "Systém pripravil bezpečný záložný návrh (fallback), pretože niektoré údaje chýbajú alebo sa nepodarilo získať plnú AI odpoveď.",
        "quick_snapshot": {
            "rent": "Neuvedené / na overenie",
            "deposit": "Neuvedené / na overenie",
            "dates": "Vyžaduje kontrolu dátumov",
            "unclear_count": len(missing),
        },
        "found_facts": [
            line.strip()
            for line in (dorm_notice + "\n" + rental_terms + "\n" + student_notes).splitlines()
            if line.strip()
        ][:6],
        "missing_or_unclear": missing,
        "checklist": [
            "Overte presnú mesačnú sumu vrátane energií a poplatkov.",
            "Overte výšku kaucie a presné podmienky jej vrátenia po skončení nájmu.",
            "Porovnajte dátum uvoľnenia internátu s dátumom prevzatia bytu.",
        ],
        "draft_message": (
            "Dobrý deň, mal by som záujem o prenájom a chcel by som si vopred overiť "
            "presnú mesačnú cenu vrátane energií, výšku kaucie, dátum nástupu a základné podmienky zmluvy. "
            "Viete mi prosím tieto údaje upresniť? Ďakujem."
        ),
        "human_review_note": f"Bezpečný režim / kontrola človekom: {reason}. Pred odoslaním správu upravte a doplňte chýbajúce údaje.",
    }


def analyze_case(case_dir: Path) -> dict:
    """Spustí analýzu vstupných podkladov cez PERUN (OpenAI-kompatibilné API)."""
    files = load_case_files(case_dir)
    dorm_notice = files["dorm_notice.txt"]
    rental_terms = files["rental_terms.txt"]
    student_notes = files["student_notes.txt"]

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "[https://api.telit-hackathon2026.com/v1](https://api.telit-hackathon2026.com/v1)").strip()
    model = os.getenv("LLM_MODEL", "").strip()

    if (
        not api_key
        or api_key == "your_perun_api_key_here"
        or api_key == "your_api_key_here"
        or not base_url
        or not model
        or model == "model_name_here"
    ):
        return _fallback_result(
            "nie sú nastavené platné LLM_API_KEY, LLM_BASE_URL alebo LLM_MODEL v súbore .env",
            dorm_notice,
            rental_terms,
            student_notes,
        )

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(dorm_notice, rental_terms, student_notes)},
            ],
        )
        raw_content = response.choices[0].message.content or ""
        parsed = _extract_json(raw_content)

        missing_list = parsed.get("missing_or_unclear") or []
        return {
            "summary": parsed.get("summary", ""),
            "quick_snapshot": build_quick_snapshot(parsed, missing_list),
            "found_facts": parsed.get("found_facts", []),
            "missing_or_unclear": missing_list,
            "checklist": parsed.get("checklist", []),
            "draft_message": parsed.get("draft_message", ""),
            "human_review_note": parsed.get(
                "human_review_note",
                "Ide o návrh (Draft). Pred podpisom zmluvy alebo odoslaním správy si všetko osobne overte.",
            ),
        }
    except Exception as exc:
        return _fallback_result(f"chyba pri volaní PERUN API ({exc})", dorm_notice, rental_terms, student_notes)