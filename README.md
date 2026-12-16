# Warm Intro

A local MCP server that helps students find alumni worth emailing about internships, starting with Duke.
An independent student project, not affiliated with or endorsed by Duke University.

**Status: early foundation.** It works, but its ranking is a set of starting guesses, not measured data.

## What it does

1. Saves a profile taken from your resume.
2. Takes contacts you add or import (CSV or LinkedIn's `Connections.csv`).
3. Ranks them by how likely they are to reply and how well they fit your goals.
4. Saves email drafts and opens them in Apple Mail. **It never sends.** You do.

It does not scrape LinkedIn or any alumni directory. The skill's research uses public web pages only.

## The skill: Reddy's Internship Aid

A Claude skill that runs the whole process: it learns your interests (reading your recent Claude Code and Codex prompts only if you say yes), sends agents to research openings, employers and alumni on public pages, then ranks and drafts.

After the setup below, add the skill:

```sh
mkdir -p ~/.claude/skills && cp -R skills/reddys-internship-aid ~/.claude/skills/
```

Then ask: **"Use Reddy's Internship Aid to help me find an internship."**

It also checks eligibility before you apply, tracks deadlines, suggests one follow-up, and helps you prepare for chats and interviews. Some of these ideas come from [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search) by Mads Lorentzen and contributors (MIT), rewritten here. Resume tailoring adapts ideas from [ResumeSkills](https://github.com/Paramchoudhary/ResumeSkills) (MIT).

## Set up (Mac)

You need [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code).

```sh
git clone https://github.com/higamer312/warm-intro.git
cd warm-intro
claude mcp add --scope user warm-intro -- uv --directory "$PWD" run warm-intro
```

Then start `claude` and try:

> Read my resume at ~/Downloads/resume.pdf and save my Warm Intro profile.
> Ask me what internships I want first.

> Import examples/contacts.csv, rank them, and draft an email to the top one.

## Finding alumni

Ask Claude: **"Help me find Duke alumni with Warm Intro."** It walks you through the search one step at a time.
You do the searching; it saves the people you choose.

## Your data

Contacts and drafts are stored in `~/.warm-intro/` on your computer, outside this repo.
What you ask Claude to read, including your resume and contacts, is sent to Anthropic to be processed.
The first time you open a draft, macOS asks to let your terminal control Mail.

## Adding a college

Copy `src/warm_intro/schools/duke.toml`, rename it, and edit the values, including `finding_steps`.

## Development

```sh
uv run pytest
```
