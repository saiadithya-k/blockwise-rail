"""Explanations that can only repeat facts.

1. facts()    collects numbered facts about one job from solver output and the published plan.
2. retrieve() finds matching clauses in a small library of official documents (TF-IDF, offline).
3. A template, or optionally an LLM, words the answer. LLM text must pass verify(): each sentence needs a citation,
   every number must exist in a cited source, and no approval language is allowed. If not, the template is used.
The language model never sees or influences the planning model.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer

from . import corridor as C
from .config import DATA, DAY, DEPT_NAME, MAX_BLOCK
from .instance import Instance, compatible
from .plan import Plan

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
FORBIDDEN = re.compile(r"\b(approved?|authori[sz]ed?|safe to|guarantee[ds]?|cleared|permission (is )?granted)\b", re.I)


def clock(t: float) -> str:
    t = int(round(t))
    d, m = divmod(t, DAY)
    return f"{DAYS[d % 7]} {m // 60:02d}:{m % 60:02d}"


@lru_cache(maxsize=1)
def library() -> list[dict]:
    return json.loads((DATA / "official" / "notes.json").read_text())


@lru_cache(maxsize=1)
def _index():
    v = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    return v, v.fit_transform([d["text"] for d in library()])


def retrieve(query: str, k: int = 2) -> list[dict]:
    v, m = _index()
    s = (m @ v.transform([query]).T).toarray().ravel()
    return [library()[i] for i in s.argsort()[::-1][:k] if s[i] > .05]


def blockers(inst: Instance, plan: Plan, jid: str, start: int, end: int) -> list[str]:
    """Which hard rules would placing this job in [start, end) break, given the rest of the plan?"""
    j = inst.job(jid)
    out = []
    for b in plan.blocks:
        others = [inst.job(x) for x in b.jobs if x != jid]
        if not others:
            continue
        if b.section == j.section and b.line == j.line and start < b.end and b.start < end \
                and not all(compatible(j, o) for o in others):
            out.append(f"the line is already blocked by {b.id} for work that cannot share a block with it")
        for o in others:
            gap = C.travel_min(b.section, j.section)
            if start < b.end + gap and b.start < end + gap:
                if o.crew == j.crew:
                    out.append(f"crew {j.crew} is needed at {b.id} with {gap} min travel")
                if j.machine and o.machine == j.machine:
                    out.append(f"machine {j.machine} is needed at {b.id} with {gap} min travel")
    return sorted(set(out))


def facts(inst: Instance, plan: Plan, jid: str, before: Plan | None = None, event: str | None = None) -> list[dict]:
    j, b = inst.job(jid), plan.block_of(jid)
    ev = plan.solver.get("evidence", {}).get(jid, {})
    out = []

    def add(kind, text):
        out.append({"id": f"F{len(out) + 1}", "kind": kind, "text": text})

    label = j.type.replace("_", " ").lower()
    if b:
        add("outcome", f"{jid} ({label}, {DEPT_NAME[j.dept]}) is planned in block {b.id} on the {j.line} line, "
                       f"{C.section_name(j.section)}, {clock(b.start)} to {clock(b.end)}.")
    else:
        add("outcome", f"{jid} ({label}, {DEPT_NAME[j.dept]}) is not in this week's plan: {plan.unscheduled[jid]}.")
    if before:
        old = before.block_of(jid)
        if old and b and abs(old.start - b.start) > 15:
            add("moved", f"It moved from {clock(old.start)} to {clock(b.start)} after this event: {event}.")
        elif old and not b:
            add("moved", f"It was planned at {clock(old.start)} and was dropped after this event: {event}.")
    if j.critical:
        add("deadline", f"It is safety-critical and must finish by {clock(j.deadline - 1)}"
            + (f"; the block ends {(j.deadline - b.end) / 60:.0f} h before that."
               if b and b.end <= j.deadline else "."))
    if ev:
        add("risk", f"The model puts the chance of failure within 14 days "
                    f"at {100 * ev['p_fail_14d']:.1f}% if it waits; "
                    f"postponing it is priced at {ev['postpone_cost']:.0f} weighted delay minutes.")
        if ev.get("p50_min"):
            add("duration", f"The department asked for {ev['requested_min']} min; the model expects "
                            f"{ev['p50_min']:.0f} min in a typical case "
                            f"and up to {ev['p90_min']:.0f} min in 9 of 10 cases.")
    if b and b.level:
        add("booking", f"The block is booked for {b.end - b.start} min, "
                       f"the {100 * b.level:.0f}% level of its duration range.")
    if b and b.cost:
        add("delay", f"The block is expected to cost {b.cost['delay']:.0f} weighted train-delay minutes.")
    if b and len(b.jobs) > 1:
        add("shared", f"It shares the block with {', '.join(x for x in b.jobs if x != jid)}, so the line closes once.")
    shown = 0
    for a in ev.get("alternatives", []):
        if shown == 2 or (b and abs(a["start"] - b.start) < 60):
            continue
        why = blockers(inst, plan, jid, a["start"], a["end"])
        price = f"The slot {clock(a['start'])} was priced at {a['cost']:.0f}"
        add("alternative", f"{price}, but {why[0]}." if why else f"{price}, with no clash against the final plan.")
        shown += 1
    return out


def _query(inst, plan, jid) -> str:
    j, b = inst.job(jid), plan.block_of(jid)
    q = ["quiet slot low train delay" if b else "postponed work later week rolling plan"]
    q += ["OHE power block permit electric trains"] * j.power_off
    q += ["signal disconnection station master"] * j.disconnect
    if b and len(b.jobs) > 1:
        q.append("integrated shared block several departments")
    if b and b.end - b.start > MAX_BLOCK - 30:
        q.append("mega block four hours maximum length")
    elif b and b.level:
        q.append("block duration buffer overrun")
    return " ".join(q)


def template(fs: list[dict], docs: list[dict]) -> str:
    """Plain wording: every sentence is one fact with its citation."""
    lines = [f"{f['text']} [{f['id']}]" for f in fs]
    lines += [f"Related rule: {d['text'].split('. ')[0].rstrip('.')}. [{d['id']}]" for d in docs]
    return "\n".join(lines)


def _numbers(s: str) -> set[str]:
    s = re.sub(r"\[[^\]]*\]", " ", s)
    return {x.lstrip("0") or "0" for x in re.findall(r"\d+(?:\.\d+)?", s)}


def verify(text: str, fs: list[dict], docs: list[dict]) -> list[str]:
    """Problems that make a generated explanation unusable. Empty list = grounded."""
    src = {f["id"]: f["text"] for f in fs} | {d["id"]: f"{d['text']} {d['title']} {d['clause']}" for d in docs}
    known = set(re.findall(r"\b[A-Z]{2,}[A-Z0-9_-]*\d+\b|\b[BRG]\d+\b", " ".join(src.values())))
    out = []
    sentences = [s for s in re.split(r"(?<=\])\s+|\n+", text.strip()) if s.strip()]
    if not sentences:
        return ["empty answer"]
    for s in sentences:
        cited = [c.strip() for g in re.findall(r"\[([^\]]+)\]", s) for c in g.split(",")]
        if not cited:
            out.append(f"no citation: {s[:60]}")
            continue
        if bad := [c for c in cited if c not in src]:
            out.append(f"unknown source {bad[0]}")
            continue
        support = " ".join(src[c] for c in cited)
        if miss := _numbers(s) - _numbers(support):
            out.append(f"number {sorted(miss)[0]} is not in the cited source")
        body = re.sub(r"\[[^\]]*\]", " ", s)
        for name in re.findall(r"\b[A-Z]{2,}[A-Z0-9_-]*\d+\b|\b[BRG]\d+\b", body):
            if name not in known:
                out.append(f"unknown name {name}")
        if FORBIDDEN.search(body) and not FORBIDDEN.search(support):
            out.append("claims an approval or a guarantee")
    return out


PROMPT = """You explain a SIMULATED railway maintenance plan to a planning officer.
Use only the numbered sources. End every sentence with its source id in square brackets, like [F2].
Do not add numbers, causes, advice or approvals that are not in the sources. At most six short sentences.

Sources:
{sources}

Question: why does {job} have this outcome?"""


def call_llm(prompt: str) -> str:
    """BLOCKWISE_LLM = 'ollama:<model>' (local, free) or 'anthropic:<model>' (needs ANTHROPIC_API_KEY)."""
    kind, _, model = os.environ["BLOCKWISE_LLM"].partition(":")
    if kind == "ollama":
        url = os.environ.get("OLLAMA_URL", "http://localhost:11434") + "/api/generate"
        body, head = {"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0}}, {}
    elif kind == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        body = {"model": model, "max_tokens": 500, "messages": [{"role": "user", "content": prompt}]}
        head = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    else:
        raise ValueError(f"unknown LLM provider {kind!r}")
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", **head})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    return d["response"] if kind == "ollama" else "".join(c.get("text", "") for c in d["content"])


def explain(inst: Instance, plan: Plan, jid: str, before: Plan | None = None, event: str | None = None,
            llm=None) -> dict:
    fs = facts(inst, plan, jid, before, event)
    docs = retrieve(_query(inst, plan, jid))
    out = {"job": jid, "facts": fs, "documents": docs, "source": "template", "text": template(fs, docs), "rejected": []}
    llm = llm or (call_llm if os.environ.get("BLOCKWISE_LLM") else None)
    if llm:
        src = "\n".join([f"[{f['id']}] {f['text']}" for f in fs] + [f"[{d['id']}] {d['text']}" for d in docs])
        try:
            text = llm(PROMPT.format(sources=src, job=jid)).strip()
            problems = verify(text, fs, docs)
        except Exception as e:  # network or key problem: the template always works
            text, problems = "", [f"LLM unavailable: {type(e).__name__}"]
        if problems:
            out["rejected"] = problems
        else:
            out.update(text=text, source="llm")
    return out


