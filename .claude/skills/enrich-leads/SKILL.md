---
name: enrich-leads
description: Agent 2 ("Profiler") — reads leadgen/RAW_LEADS.csv, researches each author/business via public sources, finds contact info, and scores lead quality into leadgen/MASTER_LEADS.csv. Use when the user asks to enrich, score, profile, or qualify leads after a scan-leads run.
---

Full context and guardrails: read `D:\3wrun\leadgen\LEAD_INTENT_SYSTEM.md` first if not already in context.

# Job
For each row in `D:\3wrun\leadgen\RAW_LEADS.csv` whose `post_url` is **not**
already present in `D:\3wrun\leadgen\MASTER_LEADS.csv`, research the author
using public web search (`WebSearch`/`WebFetch`):

- Real name, business name (if they're the owner).
- Business website or Google Business listing.
- Any public email or contact method (about page, license record, FB About,
  contact form). State the source — don't fabricate one.
- General business signals if visible: review count, FSM software mentions,
  ad activity.

# Quality score (1-10, guide not formula)
Weight heavily: is this an actual owner/decision-maker, not an employee or
randomer? Then: is the pain specific and recent (not vague, not old)? Is
there a budget/hiring signal? Is contact info actually findable? Does the
niche match the current target list?

Use judgment on borderline cases — write the reasoning rather than forcing a
number that doesn't fit.

# Output
Append/update one row per lead in `D:\3wrun\leadgen\MASTER_LEADS.csv` with
columns: `post_url,author_name,business_name,email,contact_method,website,quality_score,score_reasoning,status`.

- `status`: `new` / `ready_for_outreach` / `needs_review` / `reject`.
- If you can't verify a claimed fact (email, business identity), mark
  `needs_review` rather than guessing.
- `score_reasoning`: one line, the actual reason for the number.

# Guardrails (non-negotiable)
Read-only — public sources only, nothing from private profiles or DMs, no
contacting anyone. Apply the same self-monitoring checklist as scan-leads: on
a rate-limit/CAPTCHA/login-wall signal, stop that query, log it, back off,
drop the platform if it recurs, stop the run entirely if it recurs across
multiple platforms.

# End-of-run summary (always)
Total leads enriched, top 3 highest `quality_score` leads (with one-line why),
and self-monitoring status (signals hit, where, what you did — or "no
signals detected").
