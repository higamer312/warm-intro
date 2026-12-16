"""Rank contacts. These weights are starting guesses, not measured reply rates."""

from datetime import date


def _matches(wanted: list[str], text: str) -> list[str]:
    return [w for w in wanted if w.strip() and w.lower() in text.lower()]


def score(contact: dict, profile: dict, year: int | None = None) -> dict:
    year = year or date.today().year
    reply, fit, reasons = 20, 0, []

    if contact.get("mentor"):
        reply += 35
        reasons.append("opted into mentoring")
    mine = {a.lower() for a in profile.get("affiliations", [])}
    shared = [a for a in contact.get("affiliations", []) if a.lower() in mine]
    if shared:
        reply += min(25, 12 * len(shared))
        reasons.append("shared: " + ", ".join(shared))
    if contact.get("connected"):
        reply += 10
        reasons.append("already connected")
    if contact.get("grad_year"):
        since = year - contact["grad_year"]
        if since <= 6:
            reply += 15
            reasons.append("recent graduate")
        elif since <= 12:
            reply += 8

    if hits := _matches(profile.get("target_roles", []), contact.get("role", "")):
        fit += 60
        reasons.append("role: " + ", ".join(hits))
    if hits := _matches(profile.get("target_companies", []), contact.get("company", "")):
        fit += 40
        reasons.append("company: " + ", ".join(hits))

    reply, fit = min(reply, 100), min(fit, 100)
    return {"reply": reply, "fit": fit, "score": round((reply + fit) / 2), "reasons": reasons}


def rank(contacts: list[dict], profile: dict, school: str = "", limit: int = 10,
         area: str = "") -> list[dict]:
    """Best untouched contacts first. School and area filters drop people where that is unknown."""
    pool = [
        c for c in contacts
        if c["status"] == "new"
        and (not school or c["school"].lower() == school.lower())
        and (not area or area.lower() in c["location"].lower())
    ]
    scored = [c | score(c, profile) for c in pool]
    return sorted(scored, key=lambda c: (-c["score"], c["name"]))[:limit]
