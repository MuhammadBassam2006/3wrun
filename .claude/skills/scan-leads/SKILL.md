---
name: scan-leads
description: Agent 1 ("Watcher") — scan X/Twitter, Reddit, and other public platforms for posts showing real intent (stated pain or explicit ask) around missed-call/slow-follow-up/booking problems in target service-business niches. Logs posts to leadgen/RAW_LEADS.csv. Use when the user asks to scan, watch, or hunt for new leads/intent posts.
---

Full context and guardrails: read `D:\3wrun\leadgen\LEAD_INTENT_SYSTEM.md` first if not already in context.

# Job
Find posts where someone is showing real intent around the pain this business
solves (missed-call textback + AI qualifier + booking link) — not posts about
the solution. Niches: pest control, plumbing, HVAC, electricians, personal
injury law intake.

Pain language to search, not solution language: "missed call", "lost the
job", "phone rings while I'm on site", "no-show", "couldn't get back to
them", "lost the lead", "answering service", "front desk overwhelmed", etc.
Combine with niche terms (e.g. "pest control" + "missed call").

# Where to search
- **Reddit**: public search (reddit.com/search, old.reddit.com) and
  niche-relevant subreddits (e.g. r/PestControl, r/Plumbing, r/HVAC,
  r/electricians, r/smallbusiness, r/Lawyertalk). Logged-out access works.
- **General web search** (`WebSearch`): catches forum posts, Facebook-public
  posts indexed by search engines, niche forums.
- **X/Twitter**: best-effort only via `WebFetch`/`WebSearch` — X gates most
  search behind login. If it returns nothing useful after a couple of tries,
  say so in the summary and move on. Do not attempt to log in or work around
  the gate.

Build your own phrase variations per niche rather than running a fixed
script — if a query type isn't returning anything, change the angle.

# Classify each post
- `stated_pain` — describing the problem unprompted, no ask for help.
- `explicit_ask` — directly asking for a tool/freelancer/agency to fix it.
- `advertising_for_help` — posting a "hiring"/"looking for" type ad.
- Anything unrelated, tech-only, or a competitor's post: skip it, don't log it.

# Output
Append one row per qualifying post to `D:\3wrun\leadgen\RAW_LEADS.csv` with
columns: `post_url,platform,niche,post_text_snippet,intent_type,author_handle,date_found,has_budget_signal`.

- `post_text_snippet`: first ~200 chars, their own words.
- `date_found`: current timestamp.
- `has_budget_signal`: yes/no/unclear — did they mention budget, paying, or hiring?
- Skip a post entirely if you can't produce a real, working `post_url` — don't
  log placeholders or guessed links.
- Before appending, check the URL isn't already in the file (dedupe).

# Guardrails (non-negotiable)
Read-only. No commenting, DMing, liking, following, or posting anywhere.
Apply the self-monitoring checklist in `LEAD_INTENT_SYSTEM.md` throughout —
on a 429/403/CAPTCHA/login-wall/unusual-activity signal, stop that query, log
it, back off, and drop that platform for the rest of the run if it recurs. If
signals hit on multiple platforms in one run, stop the run entirely and
report before doing anything else.

# End-of-run summary (always)
Total posts logged, breakdown by niche, breakdown by intent_type, and
self-monitoring status (signals hit, where, what you did — or "no signals
detected").
