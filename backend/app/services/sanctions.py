"""Compare customers and the people they deal with against official sanctions lists.

A name match is only a question. A person answers it on the Approvals page, and the answer is remembered.
Lists: UN Security Council, US Treasury (OFAC SDN) and UK Sanctions List, read from their official sites.
"""
import csv
import hashlib
import io
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import httpx
from sqlalchemy import insert, or_

from .. import models
from ..core.config import settings

OFAC = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/"
SOURCES = {
    "UN": {"un.xml": "https://scsanctions.un.org/resources/xml/en/consolidated.xml"},
    "OFAC": {"sdn.csv": OFAC + "SDN.CSV", "alt.csv": OFAC + "ALT.CSV"},
    "UK": {"uk.csv": "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv"},
}
MAX_BYTES = 200_000_000
RULES = 2
THRESHOLD = 0.82
RARE_ENOUGH = 12  # measured on the real lists: lower finds more short names and asks more needless questions


# 1. Read the lists. Each reader gives (published, [(ref, name, details)])

def _details(kind, *parts):
    return ". ".join([kind] + [" ".join(p.split()) for p in parts if p and p.strip()])[:500]


def read_un(files):
    root, rows = ET.fromstring(files["un.xml"]), []
    for path, kind in (("INDIVIDUALS/INDIVIDUAL", "Person"), ("ENTITIES/ENTITY", "Organisation")):
        for e in root.iterfind(path):
            text = lambda tag: ", ".join(dict.fromkeys(x.text.strip() for x in e.iterfind(tag) if x.text and x.text.strip()))
            born = text("INDIVIDUAL_DATE_OF_BIRTH/DATE") or text("INDIVIDUAL_DATE_OF_BIRTH/YEAR")
            details = _details(kind, born and f"Born {born}", text("NATIONALITY/VALUE"), text("UN_LIST_TYPE"))
            names = [" ".join(filter(None, (text(t) for t in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME"))))]
            # The UN marks aliases too vague to search for as low quality
            names += [a.findtext("ALIAS_NAME") or "" for tag in ("INDIVIDUAL_ALIAS", "ENTITY_ALIAS") for a in e.iterfind(tag)
                      if (a.findtext("QUALITY") or "").strip().lower() != "low"]
            rows += [(text("REFERENCE_NUMBER"), n, details) for n in names]
    return root.get("dateGenerated"), rows


def read_ofac(files):
    known, rows = {}, []
    for r in csv.reader(io.StringIO(files["sdn.csv"].decode("utf-8", "replace"))):
        # Ships and aircraft are left out: their names are often ordinary words
        if len(r) < 12 or r[2].strip().lower() in ("vessel", "aircraft"):
            continue
        clean = [c.strip().replace("-0-", "") for c in r]
        person = clean[2].lower() == "individual"
        known[clean[0]] = person, _details("Person" if person else "Organisation", clean[3], clean[11])
        rows.append((clean[0], _surname_last(clean[1], person), known[clean[0]][1]))
    for r in csv.reader(io.StringIO(files["alt.csv"].decode("utf-8", "replace"))):
        if len(r) >= 4 and r[0].strip() in known:
            person, details = known[r[0].strip()]
            rows.append((r[0].strip(), _surname_last(r[3].strip(), person), details))
    return None, rows


def _surname_last(name, person):
    last, comma, first = name.partition(",")
    return f"{first.strip()} {last.strip()}" if person and comma else name


def read_uk(files):
    table = list(csv.reader(io.StringIO(files["uk.csv"].decode("utf-8-sig", "replace"))))
    at = next((i for i, r in enumerate(table[:10]) if any(c.strip().lower() == "unique id" for c in r)), None)
    if at is None:
        raise ValueError("the column names have changed")
    head = [c.strip().lower() for c in table[at]]
    kind = next((c for c in head if c in ("individual, entity, ship", "designation type")), None)
    if "name 6" not in head or not kind:
        raise ValueError("the column names have changed")
    rows = []
    for values in table[at + 1:]:
        r = defaultdict(str, zip(head, (v.strip() for v in values)))
        if not r["unique id"] or r[kind].lower() == "ship" or r["alias strength"].lower().startswith("low"):
            continue
        name = " ".join(filter(None, (r[f"name {i}"] for i in (1, 2, 3, 4, 5, 6))))
        rows.append((r["unique id"], name, _details("Person" if r[kind].lower() == "individual" else "Organisation", r["d.o.b"] and f"Born {r['d.o.b']}",
                                                    r["nationality(/ies)"], r["regime name"])))
    return " ".join(filter(None, table[0])) if at else None, rows


READERS = {"UN": read_un, "OFAC": read_ofac, "UK": read_uk}


def _download(url):
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r:
        r.raise_for_status()
        body = bytearray()
        for chunk in r.iter_bytes():
            body += chunk
            if len(body) > MAX_BYTES:
                raise ValueError("the file is far larger than expected")
    return bytes(body)


def update_lists(db, folder: str | None = None) -> list[str]:
    """Replace each list with its latest version. A list that can't be read keeps its previous version."""
    problems = []
    for source, files in SOURCES.items():
        try:
            got = {f: (Path(folder) / f).read_bytes() if folder else _download(url) for f, url in files.items()}
            published, rows = READERS[source](got)
            rows = sorted({(ref[:100], " ".join(name.split())[:500], details) for ref, name, details in rows if ref and words(name)})
            old = db.get(models.SanctionsList, source)
            if len(rows) < max(100, old.names // 2 if old else 0):
                raise ValueError(f"only {len(rows)} names were found, so it looks incomplete")
        except (OSError, ValueError, ET.ParseError, csv.Error, httpx.HTTPError) as e:
            problems.append(f"The {source} sanctions list could not be updated ({type(e).__name__}: {e})")
            continue
        version = hashlib.sha256(repr(rows).encode()).hexdigest()
        if not old or old.version != version:
            db.query(models.SanctionedName).filter_by(source=source).delete()
            db.execute(insert(models.SanctionedName), [{"source": source, "ref": r, "name": n, "details": d} for r, n, d in rows])
        db.merge(models.SanctionsList(source=source, published=(published or "")[:40] or None, fetched_at=datetime.utcnow(), names=len(rows), version=version))
        db.add(models.AuditLog(action="SANCTIONS_LIST_UPDATED", entity_type="SanctionsList", entity_id=source, meta_data=f"names={len(rows)}, version={version[:12]}"))
        db.commit()
    return problems


_last_try = datetime.min


def refresh(db) -> list[str]:
    """Update daily, once someone has loaded the lists for the first time. A failed update is retried hourly."""
    global _last_try
    now, lists = datetime.utcnow(), db.query(models.SanctionsList).all()
    if not lists or not settings.SANCTIONS_UPDATE_HOURS or now - _last_try < timedelta(hours=1):
        return []
    if len(lists) == len(SOURCES) and now - min(s.fetched_at for s in lists) < timedelta(hours=settings.SANCTIONS_UPDATE_HOURS):
        return []
    _last_try = now
    return update_lists(db)


# 2. Compare names

NOISE = set("al el ul as ash bin ibn bint ben the of and for de la mr mrs ms dr eng haji hajji sheikh shaikh "
            "ltd limited llc llp lp inc incorporated corp corporation co company plc gmbh ag sa sarl bv nv spa srl pte pty pvt private jsc ojsc pjsc ooo oao fze fzco fzc dmcc est".split())


@lru_cache(200_000)
def words(name: str) -> tuple[str, ...]:
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)).casefold()
    found = re.sub(r"[^\w\s]|_", " ", re.sub(r"['’`.]", "", plain)).split()
    return tuple(w for w in found if w not in NOISE) or tuple(found)


@lru_cache(200_000)
def _sound(word: str) -> str:
    """The same for common spellings of one name: Mohammed and Muhamad, Qaddafi and Gadafi"""
    s = word.replace("ph", "f").replace("kh", "h").replace("gh", "g").replace("ck", "k").translate(str.maketrans("qgczvj", "kkksfy"))
    s = ("a" if s[0] in "aeiou" else s[0]) + re.sub(r"[aeiouy]", "", s[1:])
    return re.sub(r"(.)\1+", r"\1", s)


@lru_cache(500_000)
def _alike(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if len(a) == 1 or len(b) == 1:
        return 0.7 if a[0] == b[0] else 0.0  # an initial
    ratio = SequenceMatcher(None, a, b).ratio()
    return max(ratio, 0.9) if _sound(a) == _sound(b) and len(_sound(a)) > 1 and ratio >= 0.6 else ratio if ratio >= 0.8 else 0.0


class Matcher:
    # ponytail: every name in memory (about 60,000); move to a search index if lists grow tenfold
    def __init__(self, names):
        self.names = [(n, words(n.name)) for n in names]
        self.by_sound, self.joined, seen = defaultdict(set), defaultdict(set), Counter()
        for i, (_, ws) in enumerate(self.names):
            self.joined["".join(ws)].add(i)
            for s in {_sound(w) for w in ws}:
                self.by_sound[s].add(i)
                seen[s] += 1
        # A rare name says far more than "Mohammed" or "trading"
        self.weight = {s: math.log(1 + len(self.names) / n) for s, n in seen.items()}
        self.rarest = math.log(1 + len(self.names))

    def _w(self, word):
        return self.weight.get(_sound(word), self.rarest)

    def score(self, a, b) -> float:
        """0-1: how much of both names is shared, rare words counting most"""
        shared, left, every = 0.0, list(b), len(a) > 1
        for w in sorted(a, key=self._w, reverse=True):
            best = max(left, key=lambda x: _alike(w, x), default=None)
            alike = _alike(w, best) if best else 0.0
            every = every and alike >= 0.9
            if alike:
                shared += alike * (self._w(w) + self._w(best))
                left.remove(best)
        score = shared / (sum(map(self._w, a)) + sum(map(self._w, b)))
        # Payments often leave out middle names. If all that was given fits, and is unusual enough, ask
        return max(score, THRESHOLD) if every and sum(map(self._w, a)) >= RARE_ENOUGH else score

    def find(self, name: str) -> list[tuple[float, object]]:
        """The best match for each listed party, strongest first"""
        ws = words(name)
        joined = "".join(ws)
        if len(joined) < 4:
            return []
        exact, hits = self.joined.get(joined, set()), Counter()
        if len(ws) > 1:  # one word alone has to match exactly
            for s in {_sound(w) for w in ws}:
                hits.update(self.by_sound.get(s, ()))
        best = {}
        for i in exact | {i for i, _ in hits.items() if len(self.names[i][1]) > 1}:
            n, listed = self.names[i]
            score = 1.0 if i in exact else self.score(ws, listed)
            if score >= THRESHOLD and score > best.get((n.source, n.ref), (0,))[0]:
                best[n.source, n.ref] = score, n
        return sorted(best.values(), key=lambda m: -m[0])


_matcher = None, None


def current_version(db) -> str | None:
    parts = [f"{s.source}:{s.version}" for s in db.query(models.SanctionsList).order_by(models.SanctionsList.source)]
    # New matching rules mean every name is compared again. Raise RULES when changing how names are compared
    return hashlib.sha256("|".join([*parts, f"{RULES}:{THRESHOLD}:{RARE_ENOUGH}"]).encode()).hexdigest() if parts else None


def check_new(db) -> int:
    """Compare every name not yet compared with the current lists. When a list changes, that is all of them."""
    global _matcher
    version = current_version(db)
    if not version:
        return 0
    stale = lambda table: or_(table.sanctions_version.is_(None), table.sanctions_version != version)
    customers = db.query(models.Customer).filter(stale(models.Customer)).all()
    parties = (db.query(models.Account.customer_id, models.Transaction.counterparty).join(models.Transaction)
               .filter(stale(models.Transaction), models.Transaction.counterparty.isnot(None)).distinct().all())
    newest = db.query(models.Transaction.id).order_by(models.Transaction.id.desc()).limit(1).scalar() or 0
    if customers or parties:
        if _matcher[0] != version:
            _matcher = version, Matcher(db.query(models.SanctionedName.source, models.SanctionedName.ref, models.SanctionedName.name, models.SanctionedName.details).all())
        known = {(m.customer_id, m.name, m.source, m.ref, m.listed_name) for m in db.query(models.SanctionsMatch)}
        found = 0
        for customer_id, name, is_customer in [(c.id, c.name, True) for c in customers] + [(i, n, False) for i, n in parties]:
            for score, listed in _matcher[1].find(name):
                key = (customer_id, name[:300], listed.source, listed.ref, listed.name)
                if key not in known:  # an answer already given stands
                    known.add(key)
                    found += 1
                    db.add(models.SanctionsMatch(customer_id=customer_id, name=name[:300], is_customer=is_customer, source=listed.source, ref=listed.ref,
                                                 listed_name=listed.name, details=listed.details, score=round(score, 3)))
        if found:
            db.add(models.AuditLog(action="SANCTIONS_MATCHES_FOUND", meta_data=f"matches={found}, version={version[:12]}"))
    else:
        found = 0
    for c in customers:
        c.sanctions_version = version
    db.query(models.Transaction).filter(models.Transaction.id <= newest, stale(models.Transaction)).update({"sanctions_version": version}, synchronize_session=False)
    db.commit()
    return found


def confirmed_findings(matches, txs) -> list[dict]:
    """Matches a person has confirmed, for the case and the report"""
    out = []
    for m in matches:
        if m.decision == "same":
            theirs = [t.txn_id for t in txs if not m.is_customer and t.counterparty and t.counterparty[:300] == m.name]
            who = "The customer" if m.is_customer else f"{m.name}, who the customer deals with,"
            out.append({"type": "sanctions_match", "score": 1.0, "severity": "HIGH", "transactions": theirs,
                        "evidence": f"{who} was confirmed by a reviewer to be {m.listed_name} on the {m.source} sanctions list (reference {m.ref})",
                        "recommendation": "Follow your sanctions procedure now: freezing and reporting to the authority are separate from this report"})
    return out
