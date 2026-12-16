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


def test_server_answers_over_mcp(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=["-c", "from warm_intro.server import main; main()"],
            env={"WARM_INTRO_HOME": str(tmp_path)},
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            result = await session.call_tool("pipeline", {})
            return names, result

    names, result = asyncio.run(run())
    assert {"rank_contacts", "save_draft", "open_draft_in_mail"} <= names
    assert not result.is_error
