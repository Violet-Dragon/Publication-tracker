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


def is_preprint(doi, venue):
    return bool(PREPRINT_DOI.match(doi) or PREPRINT_VENUE.search(venue or ""))


def year_of(item):
    return ((item.get("issued") or {}).get("date-parts") or [[None]])[0][0] or 0


def from_crossref(orcid):
    out = []
    for i in fetch(f"https://api.crossref.org/works?filter=orcid:{orcid}&rows=1000")["message"]["items"]:
        me = next((a for a in i.get("author", []) if is_orcid(a.get("ORCID"), orcid)), {})
        out.append({"doi": i["DOI"].lower(), "title": (i.get("title") or [""])[0], "item": i, "type": i.get("type"),
                    "venue": (i.get("container-title") or [""])[0], "me": f"{me.get('given', '')} {me.get('family', '')}",
                    "year": year_of(i), "affil": verdict(x.get("name") for x in me.get("affiliation", []))})
    return out


def from_crossref_by_name(name):
    """Papers that carry no ORCID iD for this person, but name them at MSSL."""
    query = urllib.parse.urlencode({"query.author": name, "query.affiliation": "Mullard Space Science Laboratory", "rows": 200})
    out = []
    for i in fetch("https://api.crossref.org/works?" + query)["message"]["items"]:
        for a in i.get("author", []):
            if (a.get("family") and not a.get("ORCID") and full_name_fits(name, f"{a.get('given', '')} {a['family']}")
                    and verdict(x.get("name") for x in a.get("affiliation", [])) == "yes"):
                out.append({"doi": i["DOI"].lower(), "title": (i.get("title") or [""])[0], "item": i, "type": i.get("type"),
                            "venue": (i.get("container-title") or [""])[0], "me": "", "year": year_of(i), "affil": "yes"})
                break
    return out


def find_me(work, orcid):
    return next((a for a in work.get("authorships") or [] if is_orcid((a.get("author") or {}).get("orcid"), orcid)), None)


def from_openalex(orcid, problems, name):
    out = []
    for page in range(1, 6):
        url = (f"https://api.openalex.org/works?filter=author.orcid:{orcid}&per-page=200&page={page}"
               "&select=id,doi,display_name,type,publication_year,primary_location,is_authors_truncated,authorships")
        try:
            works = (retry(fetch, url))["results"]
        except Exception:
            if page == 1:
                raise
            problems.append(f"OpenAlex only answered in part for {name}, so some papers may be missing.")
            break
        for w in works:
            me = find_me(w, orcid)
            doi = DOI.search((w.get("doi") or "").lower())
            out.append({"doi": doi[0] if doi else "", "title": w.get("display_name") or "", "item": None,
                        "year": w.get("publication_year") or 0, "type": w.get("type"), "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "",
                        "me": ((me or {}).get("author") or {}).get("display_name") or "",
                        # lists of papers carry only the first 100 authors
                        "cut": (w.get("id") or "").split("/")[-1] if not me and w.get("is_authors_truncated") else "",
                        "affil": verdict(openalex_places(me or {}))})
        if len(works) < 200:
            break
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


def lookup(name, orcid, problems, known):
    """This person's MSSL papers, and the ones where the record leaves it open.
    One entry per paper, even if it also has a preprint. None if nothing could be read."""
    works, reached = [], 0
    for source, function in (("Crossref", lambda: retry(from_crossref, orcid)),
                             ("OpenAlex", lambda: from_openalex(orcid, problems, name))):
        try:
            works += function()
            reached += 1
        except Exception as e:
            print(f"{source}, {name}: {e}")
            problems.append(f"{source} could not be reached for {name}, so some papers may be missing.")
    if not reached:
        return None
    try:
        works += retry(from_crossref_by_name, name)
    except Exception as e:
        print(f"Crossref by name, {name}: {e}")
        problems.append(f"The search by name failed for {name}, so some papers may be missing.")
    settled = known | {w["doi"] for w in works if w["affil"] == "yes"}
    for w in works:
        if w.get("cut") and w["doi"] not in settled:
            try:
                me = find_me(retry(fetch, f"https://api.openalex.org/works/{w['cut']}?select=authorships"), orcid)
                w["affil"] = verdict(openalex_places(me or {}))
            except Exception as e:
                print(f"{w['doi']}: {e}")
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
        best[key] = {**(w if not old or score(w) > score(old) else old), "affil": affil}
    accept = {"yes", "bare"} if any(w["affil"] == "yes" for w in best.values()) else {"yes"}
    papers = [w for w in best.values() if w["doi"]
              and not ABSTRACT_DOI.match(w["doi"]) and not ABSTRACT_VENUE.search(w["venue"])]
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
                "To add one, open **People** on the website, press **Check for new** beside the name, open the "
                "**Not added** lists, tick the paper and press **Add**. If it is not an MSSL paper, do nothing.", ""]
        out += [line(w) + f" ({w['why']})" for w in doubtful] + [""]
    if out:
        out += ["Each paper is listed only once. Close this issue when you are done."]
    return "\n".join(out)


def main():
    weekly = os.environ.get("WEEKLY") == "true"
    body = "everyone" if weekly else os.environ.get("ISSUE_BODY", "").replace("\r", "")
    bib_file, people_file, ignored_file = (HERE / f for f in ("papers.bib", "people.csv", "ignored.txt"))
    with open(people_file, encoding="utf-8-sig", newline="") as f:
        members = [{k: (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]
    if body.strip() == "everyone":
        # Someone is left out 18 months after their end date
        cutoff = (datetime.date.today() - datetime.timedelta(days=548)).isoformat()
        people = [(m["name"], m["orcid"].upper()) for m in members
                  if m.get("orcid") and not (m.get("ends") and m["ends"] < cutoff)]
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
    member_ids = {m.get("orcid", "").upper() for m in members}
    for name, orcid in people:
        result = lookup(name, orcid, problems, known)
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
        append(people_file, "\n".join(f"{n},{o},," for n, o in new_people))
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
