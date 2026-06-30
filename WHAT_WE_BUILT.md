# What we've built — in plain English

A simple tour of the project so far. No jargon. If you read only this file, you'll understand
what exists, what it does, and why.

> ⚠️ Everything is running on **fake "SYNTHETIC" framework text** right now, so we can build and
> test before plugging in the real official documents. Any "child" mentioned is made up.

---

## 1. What is this product?

Childcare educators in Australia have to write a *lot* of paperwork about the children in their
care. One of the most common is a **"learning story"** — a short write-up of something a child did,
and how it connects to the official national learning frameworks (EYLF, NQS).

Writing these well takes time, and they must correctly reference the official rules.

**Our app does the first draft for them.** An educator types a few quick notes; the app writes a
polished learning story that links the child's activity to the right official outcomes, **shows
exactly which official text it relied on**, flags anything it isn't sure about, and then **a human
educator reviews and edits it** before it's ever saved. The app never submits anything by itself.

---

## 2. The three promises (these are the whole point)

1. **It never makes things up.** Every time the app references an official rule, it must point to
   the exact piece of official text behind it — like footnotes in an essay. If it can't find
   support, it says *"⚠ unsupported — educator to confirm"* instead of inventing something. It
   especially **never invents milestones about a child** (e.g. "can now count to 20").
2. **It protects children's data.** It works from a code name (like `C-0420`) instead of a real
   name, keeps children's information out of all logs, and only sends data out of the system at
   **one single, deliberate moment** (the AI writing step). Everything else happens in-house.
3. **A human is always in charge.** Nothing is ever "final" without an educator reviewing,
   editing, and explicitly approving it.

---

## 3. What's working today (Phase 1: "the engine")

We built the hardest, most important part first: the engine that turns notes into a **grounded,
cited draft**. It runs end-to-end right now.

Here's the engine working on a real example (you can run this yourself — see section 7):

> **Notes typed by educator:** *"Built a tall block tower with a peer. It fell over. Said it needs
> to be fatter at the bottom, rebuilt it with a wider base, then invited a friend to add a roof."*
>
> **The app produced:**
> - An **observation** of what the child did (taken straight from the notes).
> - Two **framework links**: to *Outcome 2 (contributing with others)* and *Outcome 4 (persistence
>   & problem-solving)* — each with a clickable citation `[S1]`, `[S2]`.
> - A suggested **next step**.
> - A **"sources" panel** showing the exact official passages it used.
> - A green ✅ from the automatic checker: every citation is real, nothing about the child was
>   invented.

---

## 4. How it works, step by step

Think of it like a very careful research assistant:

1. **Load the rulebooks.** We take the official frameworks and break them into small, labelled
   pieces (each piece remembers exactly where it came from, so it can be cited later).
2. **Make them searchable by *meaning*.** Each piece is turned into a list of numbers that captures
   what it's *about* (this is called an "embedding"). It's like a librarian who understands the
   topic of a book, not just its title — so we can later find passages by meaning, not just
   keywords. **This happens entirely on our own computer** — children's data never leaves for this.
3. **Educator enters quick notes.**
4. **Find the most relevant passages.** The app searches the rulebook pieces two ways at once — by
   *meaning* and by *keyword* — and combines the results. (This combo is more reliable than either
   alone; e.g. keyword search is what catches "Regulation 87" exactly.)
5. **Write the draft.** The app asks the AI to write the learning story, but with strict rules: it
   may only cite the passages it was given, and it must describe only what the notes actually say.
6. **Check the draft automatically.** Before anyone sees it, a built-in checker verifies: every
   citation points to a real passage, no rule-claim is left uncited, and no child milestone was
   invented. Anything questionable gets flagged, not hidden.
7. **Human reviews and exports** (this review screen is the next phase to build).

---

## 5. The parts of the project, folder by folder

| Folder | In plain words |
|---|---|
| `data/` | The **rulebooks and example write-ups** (currently fake stand-ins). The app reads from here. |
| `libs/grounding/` | The **brain**: the logic for chopping up rulebooks, searching by meaning, writing the draft, and — most importantly — the **fact-checker** that enforces the "never make things up" promise. |
| `libs/appcore/` | Plumbing: settings + database connection shared by the other parts. |
| `worker/` | The **loader**: a one-time job that reads `data/`, processes it, and stores it in the database. |
| `api/` | The **server** the app talks to: you send it notes, it sends back a grounded draft. |
| `web/` | The **screens** educators will use. *(Not built yet — that's Phase 2.)* |
| `evals/` | An **automatic exam** that proves the fact-checker catches mistakes (including deliberately bad examples). Runs on every code change. |
| `infra/` | The **database setup** (the filing cabinet where everything is stored). |
| `docs/` | The detailed design write-ups, for the technical side. |
| `scripts/run_demo.py` | A **one-command demo** that runs the whole engine on your machine with no setup. |

---

## 6. The safety checks, in plain words

- **Citations must be real.** If the AI ever cites something it wasn't given, the checker rejects
  it. (We tested this with a deliberately faked citation — it gets caught.)
- **No invented milestones.** If the draft claims a child did something developmental that the
  educator's notes don't mention, it's flagged for the educator to confirm. (Also tested with a
  fake "can now read full sentences" claim — caught.)
- **Privacy by default.** Code names instead of real names; zero children's data in logs; only one
  controlled moment where any data leaves the system.
- **A paper trail.** Every draft records exactly which version of which rulebook it used, which AI
  model wrote it, and when — so any draft can be explained and audited later.

---

## 7. See it for yourself (two commands)

**The automatic exam** (proves the safety checks work — needs nothing installed):
```
python evals/run_evals.py
```

**The live engine demo** (turns notes into a grounded, cited draft on your machine):
```
.venv/Scripts/python scripts/run_demo.py
```

The full app (server + database) run steps are in the main [README](README.md).

---

## 8. What we've checked, and it passed
- ✅ 22 automated tests on the "never make things up" logic.
- ✅ The safety exam, including deliberately bad drafts that should be caught — all caught.
- ✅ The full engine, run end-to-end, producing a correctly-grounded, cited draft.
- ✅ The server starts and responds.

---

## 9. What's NOT built yet (the road ahead)

- **Phase 2 — the screens:** the educator's review page (draft + clickable citations + accept/reject
  flags), and exporting to a nice PDF/Word file.
- **Phase 3 — more testing:** expanding the automatic safety exam.
- **Phase 4 — accounts & isolation:** logins, roles (Director/Educator), and keeping each childcare
  service's data strictly separate, plus consent tracking.
- **Phase 5 — more document types:** incident/injury records and quality-improvement plans.
- **Phase 6 — billing & launch:** subscriptions and going live.

---

## 10. Honest limitations right now
- The framework text is a **fake placeholder** — the real official documents need to be plugged in.
- The **writing step uses a simple stand-in** unless an AI key (Anthropic) is added; the search and
  safety-checking are already the real thing.
- The **database hasn't been run on this machine** yet (it needs Docker installed), so the demo
  above runs the engine in-memory instead. The logic is identical.
