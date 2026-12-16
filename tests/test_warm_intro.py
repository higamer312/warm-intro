import asyncio
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from warm_intro import mail, ranking, server
from warm_intro.store import Store

EXAMPLE = (Path(__file__).parent.parent / "examples" / "contacts.csv").read_text()
PROFILE = {"target_roles": ["software"], "affiliations": ["robotics club"]}


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = Store(tmp_path / "t.db")
    monkeypatch.setattr(server, "store", lambda: s)
    return s


def test_import_is_idempotent(store):
    assert store.import_csv(EXAMPLE) == 2
    assert store.import_csv(EXAMPLE) == 0


def test_likely_replier_outranks_senior_title(store):
    store.import_csv(EXAMPLE)
    top = ranking.rank(store.contacts(), PROFILE, "Duke University")
    assert [c["name"] for c in top] == ["Sample Alum One", "Sample Alum Two"]
    assert "opted into mentoring" in top[0]["reasons"]


def test_linkedin_export_does_not_claim_a_school(store):
    text = ('Notes:\n"some text"\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n'
            "Sam,Lee,u,,Example,Engineer,1 Jan 2026\n")
    assert store.import_csv(text, school="Duke University") == 1
    assert store.contacts()[0]["school"] == ""
    assert ranking.rank(store.contacts(), PROFILE, "Duke University") == []


def test_draft_opens_but_never_sends(store, monkeypatch):
    opened = []
    monkeypatch.setattr(mail, "open_draft", lambda *a: opened.append(a))
    cid = store.add_contact({"name": "A", "email": "a@example.com"})
    server.open_draft_in_mail(store.save_draft(cid, "Hi", "Body"))
    assert opened == [("a@example.com", "Hi", "Body")]
    assert store.contact(cid)["status"] == "drafted"
    assert "send" not in mail.SCRIPT


def test_do_not_contact_is_respected(store):
    cid = store.add_contact({"name": "A", "email": "a@example.com"})
    draft = store.save_draft(cid, "Hi", "Body")
    store.set_status(cid, "do_not_contact")
    with pytest.raises(ValueError):
        store.save_draft(cid, "Hi", "Again")
    with pytest.raises(ValueError):
        server.open_draft_in_mail(draft)


def test_school_info():
    assert server.school_info("Duke")["email_domain"] == "duke.edu"
    with pytest.raises(ValueError):
        server.school_info("nowhere")


def test_area_filter_and_old_database(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE contacts (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, "
                "company TEXT, school TEXT, source TEXT, grad_year INTEGER, affiliations TEXT, "
                "mentor INTEGER, connected INTEGER, status TEXT NOT NULL DEFAULT 'new')")
    old.close()
    s = Store(path)
    s.add_contact({"name": "A", "location": "Durham, NC"})
    s.add_contact({"name": "B"})
    assert [c["name"] for c in ranking.rank(s.contacts(), PROFILE, area="durham")] == ["A"]


def test_follow_up_is_due_once(store):
    from datetime import date, timedelta
    cid = store.add_contact({"name": "A"})
    store.set_status(cid, "sent")
    later = date.today() + timedelta(days=11)
    assert store.follow_ups_due() == []
    assert [c["id"] for c in store.follow_ups_due(today=later)] == [cid]
    store.set_status(cid, "followed_up")
    with pytest.raises(ValueError):
        store.set_status(cid, "sent")
    assert store.follow_ups_due(today=later) == []


def test_openings_update_in_place_and_sort_by_deadline(store):
    store.save_opening("Later", "Intern")
    first = store.save_opening("Soon", "Intern", link="https://example.com", deadline="2027-01-05")
    assert store.save_opening("Soon", "Intern", status="applied") == first
    soon, later = store.openings()
    assert (soon["company"], soon["status"], soon["deadline"]) == ("Soon", "applied", "2027-01-05")
    assert soon["link"] == "https://example.com" and later["company"] == "Later"


def test_guide_has_steps():
    guide = server.how_to_find_alumni("duke")
    assert guide["steps"] and guide["directory_url"].startswith("https://")
    assert "Duke University" in guide["when_adding_contacts"]


def test_linkedin_contact_can_be_completed(store):
    store.import_csv("First Name,Last Name,Company,Position\nSam,Lee,Example,Engineer\n")
    cid = store.contacts()[0]["id"]
    server.update_contact(cid, school="Duke University", email="sam@example.com")
    assert [c["id"] for c in ranking.rank(store.contacts(), PROFILE, "Duke University")] == [cid]
    assert store.contact(cid)["company"] == "Example"


def test_server_workflow_over_mcp(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=["-c", "from warm_intro.server import main; main()"],
            env={"WARM_INTRO_HOME": str(tmp_path)},
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            prompt = await session.get_prompt("find_alumni", {})
            assert "how_to_find_alumni" in prompt.messages[0].content.text
            calls = [
                ("how_to_find_alumni", {}),
                ("save_profile", {"name": "S", "school": "Duke University", "summary": "x",
                                  "target_roles": ["software"], "affiliations": ["Robotics Club"]}),
                ("add_contact", {"name": "A", "role": "Software Engineer", "grad_year": 2023,
                                 "affiliations": ["Robotics Club"]}),
                ("update_contact", {"contact_id": 1, "email": "a@example.com", "mentor": True}),
                ("list_contacts", {}),
                ("rank_contacts", {}),
                ("save_draft", {"contact_id": 1, "subject": "Hi", "body": "Body"}),
                ("record_outcome", {"contact_id": 1, "status": "sent"}),
                ("follow_ups_due", {}),
                ("save_opening", {"company": "C", "role": "Intern", "deadline": "2027-01-05"}),
                ("list_openings", {}),
                ("pipeline", {}),
            ]
            for tool, args in calls:
                result = await session.call_tool(tool, args)
                assert not result.is_error, (tool, result.content)

    asyncio.run(run())
