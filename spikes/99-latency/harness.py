#!/usr/bin/env python3
"""Latency harness for wayfinder ticket #99 — LLM call time vs the 30s add-on cap.

Measures wall-clock end-to-end time for the three add-on operations (classify,
summarise, draft) across three thread sizes and several models. Synthetic mail
only (NFR-01). Respects free-tier RPM by spacing calls per model.
"""
import json, os, ssl, sys, time, urllib.request, statistics

API_KEY = os.environ["API_KEY"]
BASE = "https://generativelanguage.googleapis.com/v1beta/models"
CTX = ssl.create_default_context()

# ---------------------------------------------------------------- fixtures
SHORT = """From: facilities@monash.edu
Subject: Lift outage — Hargrave-Andrew Library

The east lift in the Hargrave-Andrew Library is out of service until Thursday
while the motor is replaced. Please use the west lift or the stairwell near the
Wellington Road entrance. We apologise for the disruption.
"""

MEDIUM = """From: r.singh@example.edu
Subject: Re: FIT3162 mid-semester pitch — slot swap?

Hi Max,

Our group is presenting in the 11am block on the 11th but two of our members
have a clinical placement that morning that we can't move. Would your group be
open to swapping into the 11am slot and taking our 2pm one instead?

I've checked with the tutor and she said it's fine as long as both groups agree
and we tell her before the Friday before. Let me know either way — if it doesn't
work we'll ask the other groups.

Thanks,
Rav

> On Tue, Max Fergie wrote:
> Hi Rav, just confirming our group is down for the 2pm block on the 11th? The
> spreadsheet has us in two places and I want to be sure before we build the
> deck around it.
>
>> On Mon, R Singh wrote:
>> Hi all, the sign-up sheet for pitch slots is now open. Please put your group
>> down for one of the four blocks. First in best dressed. There are only two
>> afternoon blocks so if you have a preference get in early. The tutor will
>> confirm the final allocation on the Friday before.
"""

LONG = """From: p.cripps@example.com
Subject: Re: Frank — architecture questions before we start building

""" + "\n\n".join(
    f"""> Message {i} in thread:
> Following up on the point about where the classification actually runs. If we
> put it in the add-on callback we're bound by the thirty second ceiling, but if
> we move it to a time-driven trigger we get the longer script runtime and the
> user never waits. The counter-argument is that a trigger means the label is
> stale for anything that arrived since the last run, and for an inbox triage
> tool staleness is the whole problem. I don't think we can have both without a
> backend, and a backend is a fifth thing to build. Thoughts? We also still need
> to decide the label vocabulary before any of this is testable, because the
> evaluation suite needs fixed classes to score against and Ganpatth is blocked
> on that for the benchmark corpus work. Can we settle it in the Thursday
> meeting rather than over email?"""
    for i in range(1, 9)
)

THREADS = {"short": SHORT, "medium": MEDIUM, "long": LONG}

STYLE_PROFILE = """Writing style profile for this user:
- Greets with the first name only, no "Dear".
- Short paragraphs, usually two or three sentences.
- Direct, mildly informal; uses "happy to" and "let me know".
- Signs off with "Cheers, Max".
- Never uses exclamation marks."""

# ---------------------------------------------------------------- prompts
def classify_req(thread):
    return {
        "contents": [{"parts": [{"text": f"Classify the urgency of this email thread.\n\n{thread}"}]}],
        "systemInstruction": {"parts": [{"text":
            "You triage a user's inbox. Return the urgency of the thread and a one-line reason."}]},
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "urgency": {"type": "STRING", "enum": ["URGENT", "ACTION_NEEDED", "FYI", "IGNORE"]},
                    "reason": {"type": "STRING"},
                },
                "required": ["urgency", "reason"],
            },
            "maxOutputTokens": 2048,
        },
    }

def summarise_req(thread):
    return {
        "contents": [{"parts": [{"text": f"Summarise this email thread in at most three bullet points.\n\n{thread}"}]}],
        "systemInstruction": {"parts": [{"text":
            "You summarise email threads for a busy user. Be concise and factual."}]},
        "generationConfig": {"maxOutputTokens": 2048},
    }

def draft_req(thread):
    return {
        "contents": [{"parts": [{"text":
            f"{STYLE_PROFILE}\n\nWrite a reply to the latest message in this thread, "
            f"matching the style profile above.\n\n{thread}"}]}],
        "systemInstruction": {"parts": [{"text":
            "You draft email replies on the user's behalf. The user reviews every draft before sending."}]},
        "generationConfig": {"maxOutputTokens": 2048},
    }

TASKS = {"classify": classify_req, "summarise": summarise_req, "draft": draft_req}


def call(model, body, thinking=None):
    """Returns (elapsed_seconds, in_tokens, out_tokens, think_tokens, error)."""
    body = json.loads(json.dumps(body))
    if thinking is not None:
        cfg = body.setdefault("generationConfig", {})
        cfg["thinkingConfig"] = thinking
    req = urllib.request.Request(
        f"{BASE}/{model}:generateContent?key={API_KEY}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=180) as r:
            payload = json.load(r)
        dt = time.perf_counter() - t0
    except Exception as e:
        dt = time.perf_counter() - t0
        detail = ""
        if hasattr(e, "read"):
            try:
                detail = json.loads(e.read()).get("error", {}).get("message", "")[:160]
            except Exception:
                pass
        return dt, None, None, None, f"{type(e).__name__}: {detail or e}"
    u = payload.get("usageMetadata", {})
    return (dt, u.get("promptTokenCount"), u.get("candidatesTokenCount"),
            u.get("thoughtsTokenCount"), None)


def run(plan, out_path):
    results = []
    for model, rpm, thinking, label, reps in plan:
        spacing = 60.0 / rpm + 0.5
        for task_name, builder in TASKS.items():
            for size, thread in THREADS.items():
                for rep in range(reps):
                    dt, tin, tout, tthink, err = call(model, builder(thread), thinking)
                    row = {"model": model, "variant": label, "task": task_name,
                           "size": size, "rep": rep, "seconds": round(dt, 2),
                           "in_tokens": tin, "out_tokens": tout,
                           "thinking_tokens": tthink, "error": err}
                    results.append(row)
                    print(json.dumps(row), flush=True)
                    with open(out_path, "w") as f:
                        json.dump(results, f, indent=1)
                    time.sleep(spacing)
    return results


if __name__ == "__main__":
    which = sys.argv[1]
    out = sys.argv[2]
    plans = {
        # model, free-tier RPM, thinkingConfig, label, reps
        "lite": [("gemini-3.5-flash-lite", 15, None, "default-thinking", 3),
                 ("gemini-3.5-flash-lite", 15, {"thinkingLevel": "low"}, "low-thinking", 3)],
        "flash": [("gemini-3.5-flash", 5, None, "default-thinking", 1)],
        "flash25": [("gemini-2.5-flash", 5, {"thinkingBudget": 0}, "thinking-off", 1)],
    }
    run(plans[which], out)
