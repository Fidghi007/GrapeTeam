import json
import os
import re
from datetime import datetime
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


def _parse_dates(text: str) -> list[datetime]:
    """Vytiahne dátumy vo formáte DD.MM.YYYY z textu."""
    found = []
    for m in re.findall(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b", text or ""):
        day, month, year = int(m[0]), int(m[1]), int(m[2])
        try:
            found.append(datetime(year, month, day))
        except ValueError:
            pass
    return found


def _extract_eur_amounts(text: str) -> list[float]:
    """Vytiahne peňažné sumy v EUR z textu."""
    amounts = []
    for m in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:EUR|€)", text or "", flags=re.IGNORECASE):
        try:
            amounts.append(float(m.replace(",", ".")))
        except ValueError:
            pass
    return amounts


def compute_deterministic_audit(dorm_notice: str, rental_terms: str, student_notes: str) -> dict:
    """Deterministická kontrola rozpočtu, dátumov a červených vlajok bez spoliehania sa len na LLM."""
    dorm_dates = _parse_dates(dorm_notice)
    rental_dates = _parse_dates(rental_terms)

    if dorm_dates and rental_dates:
        dorm_end = max(dorm_dates)
        flat_start = min(rental_dates)
        diff_days = (dorm_end - flat_start).days
        if diff_days > 0:
            date_gap_status = (
                f"OK ({diff_days} dní prekryv): internát končí {dorm_end.strftime('%d.%m.%Y')}, "
                f"byt je dostupný od {flat_start.strftime('%d.%m.%Y')}."
            )
        elif diff_days == 0:
            date_gap_status = (
                f"TESNÝ PRESUN (0 dní rezerva): odovzdanie internátu aj nástup do bytu sú {dorm_end.strftime('%d.%m.%Y')}."
            )
        else:
            gap = abs(diff_days)
            date_gap_status = (
                f"RIZIKO MEDZERY ({gap} dní bez bývania): internát končí {dorm_end.strftime('%d.%m.%Y')}, "
                f"ale byt je voľný až od {flat_start.strftime('%d.%m.%Y')}."
            )
    else:
        date_gap_status = "Chýba dátum odchodu z internátu alebo dátum nástupu do bytu — nutné overiť."

    budget_amounts = _extract_eur_amounts(student_notes)
    rental_amounts = _extract_eur_amounts(rental_terms)

    rent_val = None
    energy_val = 0.0
    rent_match = re.search(r"nájomn[éa]\s*(?:je)?\s*(\d+(?:[.,]\d+)?)\s*(?:EUR|€)", rental_terms, flags=re.IGNORECASE)
    if rent_match:
        rent_val = float(rent_match.group(1).replace(",", "."))
    elif rental_amounts:
        rent_val = rental_amounts[0]

    energy_match = re.search(
        r"(?:energie|zálohy na energie)\s*(?:sú|je)?\s*(\d+(?:[.,]\d+)?)\s*(?:EUR|€)",
        rental_terms,
        flags=re.IGNORECASE,
    )
    if energy_match:
        energy_val = float(energy_match.group(1).replace(",", "."))

    budget_limit = max(budget_amounts) if budget_amounts else None
    if rent_val is not None:
        total_est = rent_val + energy_val
        if budget_limit is not None:
            if total_est <= budget_limit:
                budget_status = (
                    f"V LIMITE: odhad mesačne ~{total_est:.0f} EUR vs. rozpočet študenta {budget_limit:.0f} EUR."
                )
            else:
                over = total_est - budget_limit
                budget_status = (
                    f"NAD ROZPOČET (+{over:.0f} EUR): odhad mesačne ~{total_est:.0f} EUR "
                    f"vs. limit {budget_limit:.0f} EUR."
                )
        else:
            budget_status = f"Mesačný odhad z ponuky ~{total_est:.0f} EUR (rozpočet študenta nebol číselne zadaný)."
    else:
        budget_status = "Mesačné nájomné nie je v ponuke číselne uvedené — vysoké riziko nejasnosti."

    low_terms = (rental_terms or "").lower()
    red_flags = []
    if not low_terms.strip():
        red_flags.append("Chýbajú akékoľvek písomné podmienky prenájmu.")
    if "energie" not in low_terms:
        red_flags.append("Nie je uvedené, koľko stoja energie ani či sú v cene nájmu.")
    if "kaucia" not in low_terms and "depozit" not in low_terms:
        red_flags.append("Chýba informácia o kaucii a podmienkach jej vrátenia.")
    if "výpoved" not in low_terms:
        red_flags.append("Chýba výpovedná lehota a podmienky ukončenia zmluvy.")
    if "protokol" not in low_terms:
        red_flags.append("Nie je spomenutý odovzdávací protokol ani stav meračov pri preberaní bytu.")

    return {
        "budget_status": budget_status,
        "date_gap_status": date_gap_status,
        "red_flags": red_flags,
    }


def build_quick_snapshot(parsed: dict, missing_or_unclear: list[str]) -> dict:
    """Pripraví stručné karty prehľadu pre používateľa a porotu."""
    raw_snap = parsed.get("quick_snapshot") if isinstance(parsed.get("quick_snapshot"), dict) else {}
    return {
        "rent": str(raw_snap.get("rent") or "Neuvedené").strip(),
        "deposit": str(raw_snap.get("deposit") or "Neuvedené").strip(),
        "dates": str(raw_snap.get("dates") or "Neuvedené").strip(),
        "unclear_count": len(missing_or_unclear),
    }


def _merge_risk_audit(parsed: dict, det_audit: dict) -> dict:
    """Spojí deterministický audit s výstupom LLM bez duplikátov."""
    llm_audit = parsed.get("risk_audit") if isinstance(parsed.get("risk_audit"), dict) else {}
    merged_flags = list(det_audit.get("red_flags") or [])
    for flag in llm_audit.get("red_flags") or []:
        clean = str(flag).strip()
        if clean and clean not in merged_flags:
            merged_flags.append(clean)
    return {
        "budget_status": det_audit.get("budget_status") or llm_audit.get("budget_status") or "Vyžaduje kontrolu.",
        "date_gap_status": det_audit.get("date_gap_status") or llm_audit.get("date_gap_status") or "Vyžaduje kontrolu.",
        "red_flags": merged_flags[:6],
    }


def _fallback_result(reason: str, dorm_notice: str, rental_terms: str, student_notes: str) -> dict:
    """Bezpečný záložný výstup (fallback) pri chýbajúcich dátach alebo chybe API."""
    det_audit = compute_deterministic_audit(dorm_notice, rental_terms, student_notes)
    missing = list(det_audit["red_flags"])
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
        "risk_audit": det_audit,
        "found_facts": [
            line.strip()
            for line in (dorm_notice + "\n" + rental_terms + "\n" + student_notes).splitlines()
            if line.strip()
        ][:6],
        "missing_or_unclear": missing,
        "checklist": [
            "Overiť presnú mesačnú sumu vrátane energií a poplatkov.",
            "Overiť výšku kaucie a presné podmienky jej vrátenia po skončení nájmu.",
            "Dohodnúť termín obhliadky bytu a osobného stretnutia pred podpisom zmluvy.",
        ],
        "draft_message": (
            "Dobrý deň, ďakujem za informácie k bytu. Rád by som si s vami overil "
            "presnú mesačnú cenu vrátane energií, výšku kaucie a základné podmienky zmluvy, "
            "a zároveň sa dohodol na obhliadke bytu a osobnom stretnutí. Kedy by vám to prosím vyhovovalo? Ďakujem!"
        ),
        "human_review_note": f"Bezpečný režim / kontrola človekom: {reason}. Pred odoslaním správu upravte a doplňte chýbajúce údaje.",
    }


def analyze_case(case_dir: Path) -> dict:
    """Spustí analýzu vstupných podkladov cez PERUN (OpenAI-kompatibilné API)."""
    files = load_case_files(case_dir)
    dorm_notice = files["dorm_notice.txt"]
    rental_terms = files["rental_terms.txt"]
    student_notes = files["student_notes.txt"]
    det_audit = compute_deterministic_audit(dorm_notice, rental_terms, student_notes)

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.telit-hackathon2026.com/v1").strip()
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
            "risk_audit": _merge_risk_audit(parsed, det_audit),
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