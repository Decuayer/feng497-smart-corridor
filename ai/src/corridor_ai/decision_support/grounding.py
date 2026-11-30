"""Grounding validator for briefings: no invented intersections, times, numbers or events.

A briefing is JSON::

    {"summary": "... [F1] ...",
     "alerts": [{"intersection_id": "cankaya", "severity": "critical",
                 "time_range": "07:42-08:05", "fact_ids": ["F3", "F4"],
                 "text": "... [F3] ..."}]}

Every text field must cite facts inline as ``[F3]`` or ``[F3, F4]``. Each field
is checked only against the facts it cites (plus, for an alert, its
``fact_ids``):

* **fact ids** exist; the summary and every alert cite at least one fact;
* **places**: every pilot intersection named (display name, ASCII spelling or
  id) belongs to a cited fact; any other place name from the gazetteer, or any
  capitalised name followed by a road word ("X Street", "X Kavşağı", "X
  junction"), is rejected unless it is a pilot intersection;
* **times** (HH:MM, also inside ISO timestamps) lie within 1 min of a time in a
  cited fact; **dates** equal the log date;
* **numbers** match a number of a cited fact (abs 0.5 or 2 %), or a count of
  the cited facts;
* **event claims**: words for accidents, lane closures, emergency vehicles,
  sensor faults and queues need a cited fact of that kind (or the word in a
  cited fact's text); events outside the log vocabulary (fire, flood,
  injuries, police, weather, …) are rejected unless a cited fact mentions them;
* alert fields: ``intersection_id`` is a registry id that occurs in the cited
  facts, ``severity`` is info / warning / critical, ``time_range`` is grounded.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from corridor_ai.decision_support.facts import Fact, FactSheet, display_names

SEVERITIES = ("info", "warning", "critical")
_FOLD = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")

# Places in and around Izmir that are NOT pilot intersections (ASCII-folded, lower case).
GAZETTEER = (
    "bornova", "karsiyaka", "buca", "bayrakli", "cigli", "gaziemir", "balcova", "narlidere",
    "karabaglar", "guzelbahce", "kemeralti", "pasaport", "kordon", "goztepe", "hatay", "ucyol",
    "mavisehir", "cumhuriyet", "gundogdu", "halkapinar", "kahramanlar", "yesildere", "anadolu",
    "menemen", "torbali", "urla", "cesme", "eskiizmir", "dokuz eylul", "9 eylul", "fuar",
    "kulturpark", "sair esref", "plevne", "gazi bulvari", "gazi osman pasa", "talatpasa",
    "mursel pasa", "ankara", "istanbul", "manisa", "aydin", "bostanli", "inciralti", "agora",
    "tepecik", "kadifekale", "bahribaba", "esrefpasa", "ikicesmelik", "karatas",
)  # fmt: skip
ROAD_WORDS = (r"street|avenue|boulevard|road|square|bridge|tunnel|junction|intersection|"
              r"crossing|roundabout|caddesi|cad\.|cd\.|bulvari|bulvarı|blv\.|sokak|sokağı|sk\.|"
              r"meydani|meydanı|kavsagi|kavşağı")  # fmt: skip
NAME_STOPWORDS = {"the", "a", "an", "this", "that", "each", "every", "all", "both", "other", "next",
                  "same", "pilot", "signalised", "signalized", "corridor", "arterial", "main",
                  "busy", "eastbound", "westbound", "northern", "southern", "affected", "nearby",
                  "one", "two", "three", "four", "five", "six", "several", "multiple", "at", "on",
                  "near", "from", "and", "or", "approach", "upstream", "downstream"}  # fmt: skip

CLAIMS: tuple[tuple[str, str, frozenset[str]], ...] = (
    ("accident", r"\b(accident|crash|collision|kaza|stopped vehicle|broken[- ]down)",
     frozenset({"accident"})),
    ("lane closure", r"\b(lane closure|closed lane|lane (is |was |were )?(closed|blocked)|"
                     r"blocked lane|roadworks?|road ?works|closure)",
     frozenset({"accident", "lane_closure"})),
    ("emergency vehicle", r"\b(ambulance|fire ?trucks?|fire engines?|fire brigade|firebrigade|"
                          r"emergency vehicles?|pre-?empt\w*|green corridor|priority request)",
     frozenset({"emergency"})),
    ("sensor fault", r"\b(sensors?|cameras?|detectors?)\b[^.]{0,30}\b(offline|outage|fault|"
                     r"failure|down|missing|lost)",
     frozenset({"sensor_fault"})),
    ("forecast", r"\b(forecast\w*|predict\w*|expected (to|above)|likely to|probabilit\w*)",
     frozenset({"forecast"})),
    ("queue", r"\b(congest\w*|queu\w*|jam\w*|backlog|spill ?back|tailback)",
     frozenset({"congestion"})),
)  # fmt: skip
UNSUPPORTED = (r"\bfire\b(?! ?(truck|engine|brigade))|\bflood\w*|\bprotest\w*|\bdemonstration|"
               r"\bpower (outage|cut|failure)|\bsignal (failure|fault|malfunction|outage)|"
               r"\bpedestrian|\binjur\w*|\bfatal\w*|\bdeath|\bdead\b|\bkilled|\bcasualt\w*|"
               r"\bpolice|\bweather|\brain\w*|\bsnow\w*|\bfog\b|\bconstruction|\boil spill|"
               r"\blandslide|\bearthquake|\bstrike\b|\bparade|\bconcert|\bfootball|\bmatch\b|"
               r"\bholiday|\bschool")  # fmt: skip

CITE = re.compile(r"\[\s*(F\d+(?:\s*[,;]\s*F\d+)*)\s*\]")
ISO = re.compile(
    r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"
)
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
TIME = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?![\d:])")
IDENT = re.compile(r"\b\w*(?:[A-Za-z_]\w*\d|\d\w*[A-Za-z_])\w*(?::\w+)?\b")
NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")
TIME_RANGE = re.compile(
    r"^\s*(\d{1,2}:\d{2})\s*(?:(?:-|–|—|to)\s*(\d{1,2}:\d{2}|ongoing)?)?\s*$"
)  # "HH:MM-HH:MM", "HH:MM-ongoing" or a single "HH:MM"


def fold(s: str) -> str:
    return s.translate(_FOLD).lower()


@dataclass
class GroundingReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    format_errors: list[str] = field(default_factory=list)
    checked: Counter = field(default_factory=Counter)

    @property
    def ungrounded(self) -> int:
        return len(self.errors)


def parse_briefing(text: str) -> dict[str, Any]:
    """JSON object from model output (tolerates code fences or text around it)."""
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < i:
        raise ValueError("no JSON object in the output")
    return json.loads(s[i : j + 1])


def _aliases() -> list[tuple[str, str]]:
    """(folded alias, intersection id), longest first."""
    out = []
    for iid, name in display_names().items():
        out += [(fold(name), iid), (iid, iid), (iid.replace("_", " "), iid)]
    out += [("alsancak", "alsancak_station"), ("konak", "konak_pier"), ("montreux", "montro")]
    return sorted(set(out), key=lambda a: -len(a[0]))


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")[:2]
    return int(h) * 60 + int(m)


def _numbers(text: str) -> list[float]:
    s = ISO.sub(" ", text)
    s = DATE.sub(" ", s)
    s = TIME.sub(" ", s)
    s = CITE.sub(" ", s)
    s = IDENT.sub(" ", s)
    return [float(x.replace(",", ".")) for x in NUMBER.findall(s)]


def _allowed_numbers(cited: list[Fact]) -> list[float]:
    vals: list[float] = []
    for f in cited:
        vals += [float(v) for v in f.numbers.values()]
        vals += _numbers(f.text)
    kinds = Counter(f.kind for f in cited)
    vals += [float(len(cited))] + [float(n) for n in kinds.values()]
    return vals


def _check_text(text: str, cited: list[Fact], sheet: FactSheet, where: str,
                rep: GroundingReport) -> None:  # fmt: skip
    errs = rep.errors
    ftext = fold(text)
    cited_iids = {i for f in cited for i in f.intersection_ids}
    cited_text = " ".join(fold(f.text) for f in cited)
    # places -----------------------------------------------------------------
    masked = ftext
    for alias, iid in _aliases():
        pat = re.compile(rf"(?<![\w]){re.escape(alias)}(?![\w])")
        if pat.search(masked):
            rep.checked["places"] += 1
            if iid not in cited_iids:
                errs.append(f"{where}: intersection '{alias}' ({iid}) is not in the cited facts")
            masked = pat.sub(" ", masked)
    for place in GAZETTEER:
        if re.search(rf"(?<![\w]){re.escape(place)}(?![\w])", masked):
            rep.checked["places"] += 1
            errs.append(f"{where}: place '{place}' is not a pilot intersection and not in the log")
            masked = re.sub(rf"(?<![\w]){re.escape(place)}(?![\w])", " ", masked)
    known = {a for a, _ in _aliases()}
    # capitalised words directly before a singular road word, e.g. "Gazi Street"
    for m in re.finditer(rf"((?:[A-ZÇĞİÖŞÜ][\wçğıöşü'’]*[ \t]+){{1,4}})((?i:{ROAD_WORDS}))(?!\w)",
                         text):  # fmt: skip
        words = [w for w in m.group(1).split() if w[:1].isupper()]
        while words and fold(words[0]) in NAME_STOPWORDS:
            words = words[1:]
        if not words:
            continue
        name = fold(" ".join(words))
        if name in NAME_STOPWORDS or any(name == k or name.endswith(" " + k) for k in known):
            continue
        if name in {g for g in GAZETTEER}:
            continue  # already reported
        rep.checked["places"] += 1
        errs.append(f"{where}: place '{' '.join(words)} {m.group(2)}' is not a pilot intersection")
    # dates and times ----------------------------------------------------------
    times = [_minutes(t) for f in cited for t in f.times]
    for d, _ in ISO.findall(text):
        rep.checked["dates"] += 1
        if d != sheet.date:
            errs.append(f"{where}: date {d} is not the log date {sheet.date}")
    for d in DATE.findall(ISO.sub(" ", text)):
        rep.checked["dates"] += 1
        if d != sheet.date:
            errs.append(f"{where}: date {d} is not the log date {sheet.date}")
    for h, mi in TIME.findall(ISO.sub(lambda m: f" {m.group(2)} ", text)):
        rep.checked["times"] += 1
        t = int(h) * 60 + int(mi)
        if not any(abs(t - x) <= 1 for x in times):
            errs.append(f"{where}: time {int(h):02d}:{mi} is not in the cited facts")
    # numbers ----------------------------------------------------------------
    allowed = _allowed_numbers(cited)
    for v in _numbers(text):
        rep.checked["numbers"] += 1
        if not any(abs(v - a) <= max(0.5, 0.02 * abs(a)) for a in allowed):
            errs.append(f"{where}: number {v:g} is not in the cited facts")
    # event claims -----------------------------------------------------------
    kinds = {f.kind for f in cited}
    for label, pat, need in CLAIMS:
        for m in re.finditer(pat, ftext):
            rep.checked["claims"] += 1
            word = m.group(0)
            if not (kinds & need) and word not in cited_text:
                errs.append(f"{where}: '{word}' ({label}) is not supported by the cited facts")
                break
    for m in re.finditer(UNSUPPORTED, ftext):
        rep.checked["claims"] += 1
        if m.group(0) not in cited_text:
            errs.append(f"{where}: '{m.group(0)}' is not an event in the log")


def _cited(text: str) -> list[str]:
    return [x.strip() for m in CITE.findall(text) for x in re.split(r"[,;]", m)]


def validate(briefing: dict[str, Any] | str, sheet: FactSheet) -> GroundingReport:
    rep = GroundingReport(ok=False)
    fe = rep.format_errors
    if isinstance(briefing, str):
        try:
            briefing = parse_briefing(briefing)
        except (ValueError, json.JSONDecodeError) as exc:
            fe.append(f"output is not valid JSON: {exc}")
            return rep
    if not isinstance(briefing, dict):
        fe.append("output must be a JSON object")
        return rep
    facts = sheet.by_id()
    summary = briefing.get("summary")
    alerts = briefing.get("alerts", [])
    if not isinstance(summary, str) or not summary.strip():
        fe.append("'summary' must be a non-empty string")
        summary = ""
    if not isinstance(alerts, list):
        fe.append("'alerts' must be a list")
        alerts = []
    extra = set(briefing) - {"summary", "alerts"}
    if extra:
        fe.append(f"unexpected keys {sorted(extra)}")

    def resolve(ids: list[str], where: str) -> list[Fact]:
        out = []
        for fid in ids:
            rep.checked["fact_ids"] += 1
            if fid in facts:
                out.append(facts[fid])
            else:
                rep.errors.append(f"{where}: fact id {fid} does not exist")
        return out

    if summary:
        ids = _cited(summary)
        if not ids:
            fe.append("summary: cite the facts inline, e.g. [F1]")
        _check_text(summary, resolve(ids, "summary"), sheet, "summary", rep)
    for k, a in enumerate(alerts, start=1):
        where = f"alert {k}"
        if not isinstance(a, dict):
            fe.append(f"{where}: must be an object")
            continue
        missing = {"intersection_id", "severity", "time_range", "fact_ids", "text"} - set(a)
        if missing:
            fe.append(f"{where}: missing keys {sorted(missing)}")
        text = str(a.get("text") or "")
        fids = a.get("fact_ids") or []
        if not isinstance(fids, list) or not fids:
            fe.append(f"{where}: 'fact_ids' must be a non-empty list")
            fids = []
        ids = list(dict.fromkeys([str(x) for x in fids] + _cited(text)))
        cited = resolve(ids, where)
        if a.get("severity") not in SEVERITIES:
            fe.append(f"{where}: severity must be one of {SEVERITIES}")
        iid = a.get("intersection_id")
        if iid is not None:
            rep.checked["places"] += 1
            if iid not in display_names():
                rep.errors.append(f"{where}: intersection_id '{iid}' is not a pilot intersection")
            elif iid not in {i for f in cited for i in f.intersection_ids}:
                rep.errors.append(f"{where}: intersection_id '{iid}' is not in its cited facts")
        tr = str(a.get("time_range") or "")
        m = TIME_RANGE.match(tr)
        if not m:
            fe.append(f"{where}: time_range must look like 'HH:MM-HH:MM' (got '{tr}')")
        else:
            times = [_minutes(t) for f in cited for t in f.times]
            for t in m.groups():
                if t and t != "ongoing":
                    rep.checked["times"] += 1
                    if not any(abs(_minutes(t) - x) <= 1 for x in times):
                        rep.errors.append(f"{where}: time_range time {t} is not in the cited facts")
        if not text.strip():
            fe.append(f"{where}: 'text' must not be empty")
        _check_text(text, cited, sheet, where, rep)
    rep.ok = not rep.errors and not rep.format_errors
    return rep
