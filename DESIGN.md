# Design

**Goal:** help a student find the alumni most worth emailing about internships, and write to them well.

## Approaches considered

| Approach | Trade-off |
|---|---|
| Local MCP server used from Claude (chosen) | Little to build, no API key; no custom screens |
| SwiftUI Mac app calling the Claude API | Nicer to use; needs API billing and much more work |
| MCP server plus a SwiftUI front end | Likely next step, once the workflow is proven |

## Decisions

- Contacts are supplied by the student. No scraping.
- Drafts only. A wrong email can't be recalled, so a person presses Send.
- School details live in one file per school.
- Ranking weights are guesses until there is reply data.

## Finding alumni

The student searches by hand with a built-in guide. Buying people data was set aside (cost, accuracy,
no opt-in). Asking Duke for approved access can happen alongside.

## Next

1. Use it for 10 real Duke emails and record the replies.
2. Check what the Duke alumni directory shows students.
3. Adjust the ranking from what gets replies.
4. Then decide about the Mac app.
