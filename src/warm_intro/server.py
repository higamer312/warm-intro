"""MCP server: the tools Claude can call."""

import tomllib
from functools import cache
from importlib import resources
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from . import mail, ranking
from .store import Store

mcp = MCPServer(
    "warm-intro",
    instructions=(
        "Helps a student find alumni to email about internships. Save the student's profile "
        "from their resume, add or import contacts they provide, rank them, then draft short, "
        "honest, personal emails using only true facts. Show each draft to the student before "
        "opening it in Mail. Never invent a shared connection."
    ),
)


@cache
def store() -> Store:
    return Store()


@mcp.tool()
def school_info(school: str = "duke") -> dict:
    """Where to look for alumni at a supported school."""
    folder = resources.files("warm_intro") / "schools"
    known = {f.name.removesuffix(".toml"): f for f in folder.iterdir() if f.name.endswith(".toml")}
    if school.lower() not in known:
        raise ValueError(f"Supported schools: {', '.join(sorted(known))}")
    return tomllib.loads(known[school.lower()].read_text())


@mcp.tool()
def how_to_find_alumni(school: str = "duke") -> dict:
    """Step-by-step guide for finding alumni by hand. Use when the student has no contacts yet
    or asks where to look. Walk them through one step at a time."""
    info = school_info(school)
    return {
        "school": info["name"],
        "directory_url": info["directory_url"],
        "steps": info["finding_steps"],
        "when_adding_contacts": f'Set school to "{info["name"]}". Never guess an email address.',
    }


@mcp.prompt()
def find_alumni(school: str = "duke") -> str:
    """Guide me through finding alumni to email."""
    return (
        f"Call how_to_find_alumni for {school}. Walk me through it one step at a time, "
        "waiting for my answer before the next."
    )


@mcp.tool()
def save_profile(
    name: str, school: str, summary: str, target_roles: list[str],
    target_companies: list[str] | None = None, affiliations: list[str] | None = None,
) -> str:
    """Save the student's profile, taken from their resume and goals."""
    store().set_profile({
        "name": name, "school": school, "summary": summary, "target_roles": target_roles,
        "target_companies": target_companies or [], "affiliations": affiliations or [],
    })
    return "Profile saved."


@mcp.tool()
def get_profile() -> dict:
    """The saved student profile."""
    return store().profile()


@mcp.tool()
def add_contact(
    name: str, role: str = "", company: str = "", email: str = "", school: str = "",
    grad_year: int | None = None, affiliations: list[str] | None = None,
    mentor: bool = False, source: str = "manual", location: str = "",
) -> int:
    """Add one person the student found. Returns their id."""
    return store().add_contact({
        "name": name, "role": role, "company": company, "email": email, "school": school,
        "grad_year": grad_year, "affiliations": affiliations, "mentor": mentor, "source": source, "location": location,
    })


@mcp.tool()
def list_contacts(name_contains: str = "") -> list[dict]:
    """Saved contacts with their ids, optionally filtered by name."""
    return [c for c in store().contacts() if name_contains.lower() in c["name"].lower()]


@mcp.tool()
def update_contact(
    contact_id: int, email: str | None = None, school: str | None = None,
    role: str | None = None, company: str | None = None, grad_year: int | None = None,
    affiliations: list[str] | None = None, mentor: bool | None = None,
    location: str | None = None,
) -> str:
    """Fill in or fix a contact's details, only with facts the student confirmed."""
    store().update_contact(contact_id, {
        "email": email, "school": school, "role": role, "company": company,
        "grad_year": grad_year, "affiliations": affiliations, "mentor": mentor, "location": location,
    })
    return "Updated."


@mcp.tool()
def import_contacts(csv_path: str, school: str = "") -> str:
    """Import a CSV file (our format, or LinkedIn's Connections.csv)."""
    path = Path(csv_path).expanduser()
    if path.suffix.lower() != ".csv":
        raise ValueError("Only .csv files can be imported.")
    added = store().import_csv(path.read_text(encoding="utf-8-sig"), school=school)
    return f"Added {added} new contacts."


@mcp.tool()
def rank_contacts(school: str = "", limit: int = 10, area: str = "") -> list[dict]:
    """Best people to email next, optionally within a school and area (city or region).
    Scores are estimates, with reasons."""
    profile = store().profile()
    if not profile:
        raise ValueError("Save a profile first.")
    return ranking.rank(store().contacts(), profile, school, limit, area)


@mcp.tool()
def save_draft(contact_id: int, subject: str, body: str) -> int:
    """Save an email draft for a contact. Returns the draft id. Does not send."""
    return store().save_draft(contact_id, subject, body)


@mcp.tool()
def open_draft_in_mail(draft_id: int) -> str:
    """Open a saved draft in Apple Mail so the student can review and send it."""
    draft = store().draft(draft_id)
    contact = store().contact(draft["contact_id"])
    if not contact["email"]:
        raise ValueError("This contact has no email address.")
    if contact["status"] in ("declined", "do_not_contact"):
        raise ValueError(f"This contact is marked {contact['status']}.")
    mail.open_draft(contact["email"], draft["subject"], draft["body"])
    return "Opened in Mail. Nothing has been sent."


@mcp.tool()
def record_outcome(contact_id: int, status: str) -> str:
    """Record what happened: sent, followed_up, replied, declined, no_reply or do_not_contact."""
    store().set_status(contact_id, status)
    return "Recorded."


@mcp.tool()
def follow_ups_due(days: int = 10) -> list[dict]:
    """People emailed at least this many days ago with no reply and no follow-up yet."""
    return store().follow_ups_due(days)


@mcp.tool()
def save_opening(
    company: str, role: str, link: str = "", deadline: str = "", status: str = "saved",
) -> int:
    """Track an internship, or update its status: saved, applied, interview, offer, rejected,
    withdrawn. Deadline is YYYY-MM-DD; leave empty if the posting gives none."""
    return store().save_opening(company, role, link, deadline, status)


@mcp.tool()
def list_openings() -> list[dict]:
    """Tracked internships, soonest deadline first."""
    return store().openings()


@mcp.tool()
def pipeline() -> dict:
    """How many contacts are at each stage."""
    counts: dict[str, int] = {}
    for c in store().contacts():
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    return counts


def main() -> None:
    mcp.run()
