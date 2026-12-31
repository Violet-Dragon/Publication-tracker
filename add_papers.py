#!/usr/bin/env python3
"""Add people and all their MSSL papers, as asked for on the website's People tab.

Run by .github/workflows/add-papers.yml. The request arrives as the text of a
GitHub issue (ISSUE_BODY): a name and ORCID iD, a list of people, or "everyone" to
update the group. Papers come from Crossref and OpenAlex. A paper is added when that
person's own affiliation on it is MSSL. Some publishers record only "University
College London", which counts as MSSL for a person who has other papers naming MSSL.
The same rules are in index.html: change both together.
Python 3.8 or later, nothing else.

    python add_papers.py result.md     (result.md says what happened)

Once a week the workflow runs it for everyone with WEEKLY=true, and nobody watching. Papers
are then added as usual, and the doubtful ones are listed in check.md, a second file name.

What Crossref and OpenAlex answered about each person in people.csv is kept in saved/, so the
website opens them at once. The files hold the answers only: index.html decides what they mean.
The group column of people.csv says who is in the group. When every newer paper of someone names
other places, "no" is written there, and the weekly run then looks them up only once a year. "yes" is
a person's choice and stays. A request with "group: yes" or "group: no" only changes that column.
"""
import csv
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from check_papers import bibtex, clean, fold

HERE = Path(__file__).resolve().parent
DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>{},;]+")
MSSL = re.compile(r"mullard\s+space|\bmssl\b|space (and|&) climate physics|holmbury|\bdorking\b|rh5\s*6nt", re.I)
UCL = re.compile(r"university college london|\bucl\b", re.I)
BARE = re.compile(r"\W*(university college london|ucl)"
                  r"(\W+(ucl|university of london|london|england|uk|u\.k|gb|united kingdom))*\W*", re.I)
RANK = {"yes": 4, "dept": 3, "bare": 2, "no": 1, "unknown": 0}
ORCID = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dXx]")
PREPRINT_DOI = re.compile(r"10\.(48550|21203|22541|31223|2139)/")
PREPRINT_VENUE = re.compile(r"arxiv|research square|essoar|preprint|egusphere|ssrn", re.I)
ABSTRACT_DOI = re.compile(r"10\.5194/(egusphere-egu|epsc|egu)")
NOT_PAPERS = re.compile(r"peer-review|dataset|component|paratext|supplementary|grant")
WHY = {"unknown": "no affiliation is recorded", "dept": "it names UCL, but not MSSL",
       "bare": "it only says University College London, and no other paper by this person names MSSL"}
ABSTRACT_VENUE = re.compile(r"abstracts|general assembly|meeting", re.I)
SAVED = HERE / "saved"


def parse(body):
    """The people as (name, ORCID iD), and the DOIs to add or skip as exceptions."""
    people, lists, current = [], {"add": [], "skip": []}, None
    name = re.search(r"^name:[ \t]*(.+?)\s*$", body, re.M)
    orcid = re.search(r"^orcid:\s*(\S+)\s*$", body, re.M)
    if name and orcid:
        people.append((name[1], orcid[1]))
    for line in body.splitlines():
        line = line.strip()
        if line in ("add:", "skip:", "people:"):
            current = line[:-1]
        elif current == "people" and " " in line:
            people.append(tuple(line.split(" ", 1)[::-1]))
        elif current in lists and DOI.fullmatch(line) and line.lower() not in lists[current]:
            lists[current].append(line.lower())
    for n, o in people:
        if not ORCID.fullmatch(o) or len(n) > 80 or re.search(r"[,\"<>{}=]", n):
            sys.exit("The issue has no valid name and ORCID iD.")
    if not people:
        sys.exit("The issue has no valid name and ORCID iD.")
    return [(n, o.upper()) for n, o in people], lists["add"], lists["skip"]


def fetch(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"User-Agent": "group-paper-check/1.0", "Accept": accept})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def retry(function, *args):
    for wait in (2, 6, 20, None):
        try:
            return function(*args)
        except Exception:
            if wait is None:
                raise
            time.sleep(wait)


def is_orcid(value, orcid):
    return str(value or "").upper().endswith(orcid)


def title_key(title):
    return fold(clean(title)).replace(" ", "")


def verdict(places):
    """yes = names MSSL, dept = another part of UCL, bare = only says UCL,
    no = somewhere else, unknown = nothing recorded."""
    places = [p for p in places if p]
    ucl = [p for p in places if UCL.search(p)]
    if any(MSSL.search(p) for p in places):
        return "yes"
    if any(not BARE.fullmatch(p) for p in ucl):
        return "dept"
    return "bare" if ucl else "no" if places else "unknown"


def openalex_places(me):
    raw = [p for p in me.get("raw_affiliation_strings") or [] if p]
    known = [x.get("display_name") or "" for x in me.get("institutions") or []]
    return raw + [k for k in known if MSSL.search(k)] if raw else known


def institutions(me):
    return [x["display_name"] for x in (me or {}).get("institutions") or [] if x.get("display_name")]


def is_preprint(doi, venue):
    return bool(PREPRINT_DOI.match(doi) or PREPRINT_VENUE.search(venue or ""))


def year_of(item):
    return ((item.get("issued") or {}).get("date-parts") or [[None]])[0][0] or 0


def slim_crossref(i, mine):
    """One Crossref answer with only what index.html reads. mine says which author is the person."""
    author = lambda a: {k: a[k] for k in ("given", "family", "name") if a.get(k)}
    own = lambda a: {k: a[k] for k in ("ORCID", "affiliation") if a.get(k)} if mine(a) else {}
    return {**{k: i[k] for k in ("DOI", "title", "container-title", "issued", "type") if i.get(k)},
            "author": [{**author(a), **own(a)} for a in i.get("author", [])]}


def slim_openalex(w, orcid):
    """The same for OpenAlex. Affiliations are kept for the person, and for co-authors at MSSL."""
    def author(a):
        who, places = a.get("author") or {}, openalex_places(a)
        out = {"author": {"display_name": who.get("display_name")}}
        if is_orcid(who.get("orcid"), orcid):
            out["author"]["orcid"] = who["orcid"]
            out["raw_affiliation_strings"] = a.get("raw_affiliation_strings") or []
            out["institutions"] = [{"display_name": x.get("display_name")} for x in a.get("institutions") or []]
        elif who.get("orcid") and any(MSSL.search(p or "") for p in places):
            out["author"]["orcid"] = who["orcid"]
            out["raw_affiliation_strings"] = [next(p for p in places if MSSL.search(p or ""))]
        return out
    place = w.get("primary_location") or {}
    out = {k: w[k] for k in ("id", "doi", "display_name", "type", "publication_year") if w.get(k)}
    out["primary_location"] = {k: place[k] for k in ("raw_source_name", "landing_page_url") if place.get(k)}
    if (place.get("source") or {}).get("display_name"):
        out["primary_location"]["source"] = {"display_name": place["source"]["display_name"]}
    if (w.get("primary_topic") or {}).get("display_name"):
        out["primary_topic"] = {"display_name": w["primary_topic"]["display_name"]}
    out["authorships"] = [author(a) for a in w.get("authorships") or []]
    return out


def from_crossref(orcid, raw):
    out = []
    for i in fetch(f"https://api.crossref.org/works?filter=orcid:{orcid}&rows=1000")["message"]["items"]:
        raw[i["DOI"].lower()] = slim_crossref(i, lambda a: is_orcid(a.get("ORCID"), orcid))
        me = next((a for a in i.get("author", []) if is_orcid(a.get("ORCID"), orcid)), {})
        out.append({"doi": i["DOI"].lower(), "title": (i.get("title") or [""])[0], "item": i, "type": i.get("type"),
                    "venue": (i.get("container-title") or [""])[0], "me": f"{me.get('given', '')} {me.get('family', '')}",
                    "year": year_of(i), "affil": verdict(x.get("name") for x in me.get("affiliation", []))})
    return out


def from_crossref_by_name(name, raw):
    """Papers that carry no ORCID iD for this person, but name them at MSSL."""
    query = urllib.parse.urlencode({"query.author": name, "query.affiliation": "Mullard Space Science Laboratory", "rows": 200})
    out = []
    for i in fetch("https://api.crossref.org/works?" + query)["message"]["items"]:
        for a in i.get("author", []):
            if (a.get("family") and not a.get("ORCID") and full_name_fits(name, f"{a.get('given', '')} {a['family']}")
                    and verdict(x.get("name") for x in a.get("affiliation", [])) == "yes"):
                out.append({"doi": i["DOI"].lower(), "title": (i.get("title") or [""])[0], "item": i, "type": i.get("type"),
                            "venue": (i.get("container-title") or [""])[0], "me": "", "year": year_of(i), "affil": "yes"})
                raw[i["DOI"].lower()] = slim_crossref(i, lambda a: same_name(name, f"{a.get('given', '')} {a.get('family', '')}"))
                break
    return out


def find_me(work, orcid):
    return next((a for a in work.get("authorships") or [] if is_orcid((a.get("author") or {}).get("orcid"), orcid)), None)


def from_openalex(orcid, problems, name, raw):
    """raw is given up (None in it) when the answer is not complete, so it is not saved."""
    out = []
    for page in range(1, 6):
        url = (f"https://api.openalex.org/works?filter=author.orcid:{orcid}&per-page=200&page={page}"
               "&select=id,doi,display_name,type,publication_year,primary_location,primary_topic,is_authors_truncated,authorships")
        try:
            works = (retry(fetch, url))["results"]
        except Exception:
            if page == 1:
                raise
            problems.append(f"OpenAlex only answered in part for {name}, so some papers may be missing.")
            raw[None] = None
            break
        for w in works:
            me = find_me(w, orcid)
            doi = DOI.search((w.get("doi") or "").lower())
            raw[w.get("id") or ""] = slim_openalex(w, orcid)
            out.append({"doi": doi[0] if doi else "", "title": w.get("display_name") or "", "item": None,
                        "year": w.get("publication_year") or 0, "type": w.get("type"), "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "",
                        "me": ((me or {}).get("author") or {}).get("display_name") or "",
                        # lists of papers carry only the first 100 authors
                        "cut": (w.get("id") or "").split("/")[-1] if not me and w.get("is_authors_truncated") else "",
                        "inst": institutions(me), "affil": verdict(openalex_places(me or {}))})
        if len(works) < 200:
            break
    else:
        raw[None] = None  # there are more than five pages
    return out


def same_name(a, b):
    a, b = fold(a).split(), fold(b).split()
    return bool(a and b) and a[-1] == b[-1] and a[0][0] == b[0][0]


def full_name_fits(a, b):
    """Like same_name, but full first names must agree too (Chris fits Christopher)."""
    if not same_name(a, b):
        return False
    a, b = fold(a).split()[0], fold(b).split()[0]
    short = min(len(a), len(b))
    return short < 2 or a == b or short > 2 and (a.startswith(b) or b.startswith(a))


def lookup(name, orcid, problems, known, answers):
    """This person's MSSL papers, and the ones where the record leaves it open.
    One entry per paper, even if it also has a preprint. None if nothing could be read.
    If every search answered in full, answers[orcid] is what the website needs."""
    works, reached, raw = [], 0, {"crossref": {}, "openalex": {}, "byName": {}}
    complete = True
    for source, function in (("Crossref", lambda: retry(from_crossref, orcid, raw["crossref"])),
                             ("OpenAlex", lambda: from_openalex(orcid, problems, name, raw["openalex"]))):
        try:
            works += function()
            reached += 1
        except Exception as e:
            print(f"{source}, {name}: {e}")
            complete = False
            problems.append(f"{source} could not be reached for {name}, so some papers may be missing.")
    if not reached:
        return None
    try:
        works += retry(from_crossref_by_name, name, raw["byName"])
    except Exception as e:
        complete = False
        print(f"Crossref by name, {name}: {e}")
        problems.append(f"The search by name failed for {name}, so some papers may be missing.")
    settled = {w["doi"] for w in works if w["doi"] and w["affil"] == "yes"}
    for w in works:
        if w.get("cut") and w["doi"] not in settled:
            try:
                me = find_me(retry(fetch, f"https://api.openalex.org/works/{w['cut']}?select=authorships"), orcid)
                w["affil"], w["inst"] = verdict(openalex_places(me or {})), institutions(me)
                full = next(x for k, x in raw["openalex"].items() if k and k.endswith("/" + w["cut"]))
                if me:
                    # kept apart from the list, which has only the first 100 authors
                    full["me"] = slim_openalex({"authorships": [me]}, orcid)["authorships"][0]
            except Exception as e:
                print(f"{w['doi']}: {e}")
                complete = False
                if w["doi"] not in known:
                    problems.append(f"The affiliation of {name} could not be read for {w['doi'] or w['title']}.")
    names = {w["me"].strip() for w in works if w["me"].strip()}
    if names and not any(same_name(name, n) for n in names):
        problems.append(f"The ORCID iD {orcid} belongs to {sorted(names)[0]}, not {name}. Nothing was added.")
        return None
    score = lambda w: (bool(w["doi"]), w["type"] in ("journal-article", "article"), w["item"] is not None)
    best = {}
    for w in works:
        if not w["title"]:
            continue
        key = title_key(w["title"])
        key = key if len(key) > 25 else w["doi"] or key
        old = best.get(key)
        affil = max(w["affil"], old["affil"] if old else "unknown", key=RANK.get)
        inst = w.get("inst") or (old or {}).get("inst") or []
        best[key] = {**(w if not old or score(w) > score(old) else old), "affil": affil, "inst": inst}
    accept = {"yes", "bare"} if any(w["affil"] == "yes" for w in best.values()) else {"yes"}
    papers = [w for w in best.values() if w["doi"]
              and not ABSTRACT_DOI.match(w["doi"]) and not ABSTRACT_VENUE.search(w["venue"])]
    if complete and None not in raw["openalex"]:
        # for the list on People: the year of each paper, what it names, and where else that is
        years = [[w["year"], w["affil"]] + ([w["inst"]] if w["affil"] in ("no", "dept") else []) for w in papers
                 if w["year"] and w["affil"] != "unknown" and not NOT_PAPERS.search(w["type"] or "")]
        answers[orcid] = {"papers": sorted(years, key=str), "file": {k: [v[i] for i in sorted(v)] for k, v in raw.items()}}
    return ([w for w in papers if w["affil"] in accept],
            [w for w in papers if w["affil"] not in accept | {"no"} and not NOT_PAPERS.search(w["type"] or "")])


def record(doi):
    """Paper details from Crossref, or from doi.org for others such as arXiv."""
    try:
        return fetch("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe=""))["message"]
    except Exception:
        x = fetch("https://doi.org/" + urllib.parse.quote(doi), "application/vnd.citationstyles.csl+json")
    as_list = lambda v: v if isinstance(v, list) else [v] if v else []
    return {"DOI": doi, "title": as_list(x.get("title")), "author": x.get("author", []),
            "container-title": as_list(x.get("container-title") or x.get("publisher")),
            "issued": x.get("issued", {}),
            "type": "journal-article" if x.get("type") == "article-journal" else x.get("type")}


def records(dois):
    """Details for many papers, 40 at a time, so hundreds take seconds and not minutes."""
    out = {}
    for n in range(0, len(dois), 40):
        query = urllib.parse.urlencode({"filter": ",".join("doi:" + d for d in dois[n:n + 40]), "rows": 40})
        try:
            for item in retry(fetch, "https://api.crossref.org/works?" + query)["message"]["items"]:
                out[item["DOI"].lower()] = item
        except Exception as e:
            print(f"Batch lookup: {e}")
    return out


def entries_of(bib):
    """papers.bib cut into its entries, each with its DOI, title, and two marks."""
    out = []
    for text in re.split(r"(?m)^(?=\s*@\w+\s*\{)", bib):
        doi, title = DOI.search(text), re.search(r"\btitle\s*=\s*[{\"](.+?)[}\"]\s*,?\s*$", text, re.M | re.I)
        venue = re.search(r"\bjournal\s*=\s*[{\"](.+?)[}\"]", text, re.I)
        out.append({"text": text, "doi": doi[0].lower() if doi else "", "title": title_key(title[1]) if title else "",
                    "hidden": bool(re.search(r"\baffil\s*=\s*[{\"]?no\b", text, re.I)),
                    "preprint": is_preprint(doi[0] if doi else "", venue[1] if venue else "")})
    return out


def append(path, text):
    old = path.read_text(encoding="utf-8").rstrip()
    path.write_text(old + "\n" + text.rstrip() + "\n", encoding="utf-8")


def plain(text):
    """Text from a publisher, made safe for a GitHub issue: no links, formatting or @mentions."""
    return re.sub(r"([\\`*_\[\]<>~|])", r"\\\1", clean(text)).replace("@", "@\u200b").replace("#", "#\u200b")


def check_list(added, doubtful):
    """The issue for papers that a person should look at, or nothing."""
    line = lambda w: (f"- **{' and '.join(plain(n) for n in w['names'])}**: {plain(w['title'][:250])}"
                      + "".join(f", {plain(str(x)[:80])}" for x in (w["venue"], w["year"]) if x)
                      + f". https://doi.org/{urllib.parse.quote(w['doi'])}")
    out = []
    if added:
        out += ['### Added, but please check', "",
                'The record only says "University College London", which counts as MSSL for these people. '
                "If one is wrong, delete it from `papers.bib` and put its DOI in `ignored.txt`.", ""]
        out += [line(w) for w in added[:70]]
        if len(added) > 70:
            out += [f"- and {len(added) - 70} more, see the newest change to `papers.bib`"]
        out += [""]
    if doubtful:
        out += ["### Not added", "",
                "To add one, open **People** on the website, click the name (or use **Look up** if they are not in the group), open the "
                "**Not added** lists, tick the paper and press **Add**. If it is not an MSSL paper, do nothing.", ""]
        out += [line(w) + f" ({w['why']})" for w in doubtful] + [""]
    if out:
        out += ["Each paper is listed only once. Close this issue when you are done."]
    return "\n".join(out)


def year_ago(orcid):
    """True if this person's last complete search is a year old, or there was none."""
    try:
        saved = json.loads((SAVED / "index.json").read_text(encoding="utf-8"))[orcid]["saved"]
    except (OSError, ValueError, KeyError):
        return True
    return saved <= (datetime.date.today() - datetime.timedelta(days=364)).isoformat()


def elsewhere(papers):
    """True if this person has MSSL papers, and every newer one names only other places.
    Years without papers, and papers without an affiliation, say nothing."""
    if not any(p[1] == "yes" for p in papers):
        return False
    last = max(p[0] for p in papers if p[1] in ("yes", "bare"))
    newer = [p for p in papers if p[0] > last]
    return bool(newer) and all(p[1] == "no" for p in newer)


def write_json(path, data):
    """One paper per line, so that a weekly change stays small in the history."""
    line = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    text = ",\n".join(json.dumps(k) + ":" + ("[\n" + ",\n".join(map(line, v)) + "\n]" if isinstance(v, list) and v else line(v))
                      for k, v in data.items())
    path.write_text("{\n" + text + "\n}\n", encoding="utf-8")


def save(answers, member_ids):
    """Keep the answers for the website. Someone whose search failed keeps the older file."""
    SAVED.mkdir(exist_ok=True)
    try:
        index = json.loads((SAVED / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = {}
    for orcid, a in answers.items():
        if orcid in member_ids:
            write_json(SAVED / f"{orcid}.json", a["file"])
            index[orcid] = {"saved": datetime.date.today().isoformat(), "papers": a["papers"]}
    for path in SAVED.glob("*.json"):  # people who were taken off people.csv
        if ORCID.fullmatch(path.stem) and path.stem not in member_ids:
            path.unlink()
    write_json(SAVED / "index.json", {k: index[k] for k in sorted(index) if k in member_ids})


def move(path, orcid, group):
    """Set the group column for one person. Returns the name, or None if nobody has this iD."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.reader(f) if any(c.strip() for c in r)]
    head = rows[0]
    if "group" not in head:
        head.append("group")
    who, at = head.index("orcid"), head.index("group")
    name = None
    for row in rows[1:]:
        row += [""] * (len(head) - len(row))
        if row[who].strip().upper() == orcid:
            row[at], name = group, row[head.index("name")].strip()
    if name:
        with open(path, "w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    return name


def main():
    weekly = os.environ.get("WEEKLY") == "true"
    body = "everyone" if weekly else os.environ.get("ISSUE_BODY", "").replace("\r", "")
    bib_file, people_file, ignored_file = (HERE / f for f in ("papers.bib", "people.csv", "ignored.txt"))
    with open(people_file, encoding="utf-8-sig", newline="") as f:
        members = [{k: (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]
    member_ids = {m.get("orcid", "").upper() for m in members} - {""}
    group = re.search(r"^group:[ \t]*(yes|no)[ \t]*$", body, re.M)
    if group:
        (name, orcid), = parse(body)[0]
        name = move(people_file, orcid, group[1])
        save({}, member_ids)
        s = (f"{name} is now listed under {'Group members' if group[1] == 'yes' else 'Also published with MSSL'}." if name
             else f"**Needs a look**\n- Nobody in people.csv has the ORCID iD {orcid}, so nobody was moved.")
        Path(sys.argv[1]).write_text(s + "\n", encoding="utf-8")
        return print(s)
    if body.strip() == "everyone":
        # Left out: people who are not in the group any more, and 18 months after an end date
        cutoff = (datetime.date.today() - datetime.timedelta(days=548)).isoformat()
        due = lambda m: (m.get("group") or "").lower() != "no" or weekly and year_ago(m["orcid"].upper())
        people = [(m["name"], m["orcid"].upper()) for m in members
                  if m.get("orcid") and due(m) and not (m.get("ends") and m["ends"] < cutoff)]
        extra, skip = [], []
    else:
        people, extra, skip = parse(body)

    old = entries_of(bib_file.read_text(encoding="utf-8"))
    known = {e["doi"] for e in old if e["doi"] and not e["hidden"]}
    titles = {e["title"] for e in old if e["title"]}
    # A line is a DOI, and an ORCID iD too if it was only unticked for that person
    ignored = {}
    for line in ignored_file.read_text(encoding="utf-8").splitlines():
        doi = DOI.search(line.lower())
        if doi and not line.lstrip().startswith("#"):
            person = ORCID.search(line.replace(doi[0], " "))
            ignored.setdefault(doi[0], set()).add(person[0].upper() if person else "all")
    skip = [d for d in skip if d not in known and not ignored.get(d, set()) & {"all", people[0][1]}]

    problems, wanted, new_people, already = [], {d: None for d in extra if d not in known}, [], 0
    unsure, bare, read = {}, {}, 0
    answers = {}
    for name, orcid in people:
        result = lookup(name, orcid, problems, known, answers)
        if result is None:
            continue
        works, doubtful = result
        read += 1
        for w in doubtful:
            if not ignored.get(w["doi"], set()) & {"all", orcid}:
                unsure.setdefault(w["doi"], {**w, "why": WHY[w["affil"]], "names": {}})["names"][name] = orcid
        if orcid not in member_ids:
            if not works and not extra:
                problems.append(f"No paper by {name} lists MSSL, so {name} was not added.")
                continue
            new_people.append((name, orcid))
            member_ids.add(orcid)
        for w in works:
            if w["doi"] in known:
                already += 1
            elif not ignored.get(w["doi"], set()) & {"all", orcid} and w["doi"] not in skip:
                wanted[w["doi"]] = wanted.get(w["doi"]) or w["item"]
                # one member's record that names MSSL settles it
                mark = bare.setdefault(w["doi"], {**w, "names": {}, "sure": False})
                mark["names"][name] = orcid
                mark["sure"] = mark["sure"] or w["affil"] == "yes"

    if weekly and people and not read:
        sys.exit("Crossref and OpenAlex could not be reached. The next weekly run tries again.")

    details = records([d for d, item in wanted.items() if not item])
    entries, failed, shown, replaced, new_dois = [], [], 0, 0, set()
    for doi, item in wanted.items():
        try:
            item = item or details.get(doi) or record(doi)
            key = title_key(item["title"][0])
            new = bibtex(item, "yes")
            same = next((e for e in old if e["doi"] == doi or key and e["title"] == key), None)
            published = item.get("type") == "journal-article" and not is_preprint(doi, (item.get("container-title") or [""])[0])
            if same and same["preprint"] and published and same["doi"] != doi:
                same.update(text=new + "\n", doi=doi, preprint=False, hidden=False)
                replaced += 1
                new_dois.add(doi)
            elif same and same["hidden"] and weekly:
                # someone may have hidden it on purpose, so only a person brings it back
                if doi in bare:
                    unsure[doi] = {**bare[doi], "why": "it is hidden in papers.bib with affil = {no}, but the record names MSSL or UCL"}
            elif same and same["hidden"]:
                same["text"] = re.sub(r"(\baffil\s*=\s*[{\"]?)no\b", r"\1yes", same["text"], flags=re.I)
                same["hidden"] = False
                shown += 1
            elif same or key and key in titles:
                already += 1
            else:
                entries.append(new)
                titles.add(key)
                new_dois.add(doi)
        except Exception as e:
            print(f"{doi}: {e}")
            failed.append(doi)

    if shown or replaced:
        bib_file.write_text("".join(e["text"] for e in old), encoding="utf-8")
    if entries:
        append(bib_file, "\n" + "\n".join(entries))
    if new_people:
        append(people_file, "\n".join(f"{n},{o},,," for n, o in new_people))
    save(answers, member_ids)
    chosen = {m.get("orcid", "").upper() for m in members if m.get("group")}
    moved = [move(people_file, o, "no") for o, a in answers.items()
             if o in member_ids - chosen and elsewhere(a["papers"])]
    if skip:
        append(ignored_file, "\n".join(f"{d} {people[0][1]}" for d in skip))

    s = "".join(f"Added {n} to the group. " for n, _ in new_people) + f"Papers added: {len(entries)}."
    if already:
        s += f" Already on the website: {already}."
    if shown:
        s += f" Were hidden and now show: {shown}."
    if replaced:
        s += f" Preprints replaced by the published paper: {replaced}."
    if skip:
        s += f" Will not suggest again: {len(skip)}."
    if failed:
        problems.append("Could not be looked up, so not added: " + ", ".join(failed))
    if moved:
        s += (f"\n\nNow under Also published with MSSL, because all their newer papers name other places: {', '.join(moved)}. "
              "They are now searched for only once a year. If that is wrong, press the symbol beside the name on the website.")
    if problems:
        s += "\n\n**Needs a look**\n" + "\n".join(f"- {p}" for p in problems)
    if weekly:
        # Recent papers only: older ones are in the lists that Look up shows on the website
        since, checked_file = datetime.date.today().year - 1, HERE / "checked.txt"
        if not checked_file.exists():
            checked_file.write_text("# Doubtful papers that the weekly update has already listed: DOI and ORCID iD.\n", encoding="utf-8")
        listed = {line.strip() for line in checked_file.read_text(encoding="utf-8").splitlines()}
        fresh = lambda w: any(f"{w['doi']} {o}" not in listed for o in w["names"].values())
        added = [w for d, w in bare.items() if d in new_dois and not w["sure"]]
        doubtful = [w for d, w in unsure.items() if d not in known | new_dois and w["year"] >= since and fresh(w)
                    and ("hidden" in w["why"] or title_key(w["title"]) not in titles)]
        doubtful = doubtful[:70]  # an issue has a size limit; the rest comes next week
        if doubtful:
            append(checked_file, "\n".join(f"{w['doi']} {o}" for w in doubtful for o in w["names"].values()))
        Path(sys.argv[2]).write_text(check_list(added, doubtful), encoding="utf-8")
    Path(sys.argv[1]).write_text(s + "\n", encoding="utf-8")
    print(s)


if __name__ == "__main__":
    main()
