#!/usr/bin/env python3
"""Find the group's recent papers on Crossref and add them to papers.bib.

On GitHub: Actions > Check for new papers > Run workflow.
On a computer: python check_papers.py [months to look back, default 12]

Reads people.csv, papers.bib and ignored.txt. Papers that list MSSL for the
person are added to papers.bib. Papers with no recorded affiliation are only
named in summary.md, for someone to check. Python 3.8 or later, nothing else.
"""
import csv
import datetime
import html
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

# A paper counts when the person's affiliation contains any of these
AFFILIATION = ["mullard space science", "mssl"]
EMAIL = ""  # optional: your email, which Crossref asks for to give steadier service

API = "https://api.crossref.org/works"


def fold(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", s or ""))
    return re.sub(r"\s+", " ", s).replace("{", "").replace("}", "").strip()


def get(params):
    if EMAIL:
        params["mailto"] = EMAIL
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": "group-paper-check/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["message"]["items"]


def find_person(item, name, orcid):
    """The author entry for this person, by ORCID iD first, then by name."""
    authors = item.get("author", [])
    if orcid:
        for a in authors:
            if a.get("ORCID", "").upper().endswith(orcid.upper()):
                return a
    first, last = fold(name).split()[0], fold(name).split()[-1]
    for a in authors:
        if orcid and a.get("ORCID"):
            continue  # same name, but a different person's ORCID iD
        given, family = fold(a.get("given")).split(), fold(a.get("family")).split()
        if given and family and family[-1] == last:
            if given[0] == first or (len(given[0]) == 1 and given[0] == first[0]):
                return a
    return None


def verdict(author):
    """'yes', 'no', or 'unknown' when no affiliation was recorded."""
    names = [x.get("name", "") for x in author.get("affiliation", [])]
    names = [n for n in names if n]
    if not names:
        return "unknown"
    return "yes" if any(k in n.lower() for n in names for k in AFFILIATION) else "no"


def bibtex(item, affil):
    kind = {"journal-article": "article", "proceedings-article": "inproceedings",
            "dissertation": "phdthesis"}.get(item.get("type"), "misc")
    venue = clean((item.get("container-title") or [""])[0])
    if not venue and item.get("institution"):
        venue = clean(item["institution"][0].get("name"))
    year = (item.get("issued", {}).get("date-parts") or [[None]])[0][0] or ""
    authors = " and ".join(
        f"{clean(a['family'])}, {clean(a.get('given'))}".rstrip(", ") if a.get("family")
        else clean(a.get("name")) for a in item.get("author", []))
    field = {"inproceedings": "booktitle", "phdthesis": "school"}.get(kind, "journal")
    rows = [("title", clean((item.get("title") or [""])[0])), ("author", authors),
            (field, venue), ("year", year), ("doi", item["DOI"].lower()), ("affil", affil)]
    key = re.sub(r"[^a-z0-9]+", "-", item["DOI"].lower())
    return f"@{kind}{{{key},\n" + "".join(f"  {k} = {{{v}}},\n" for k, v in rows if v) + "}\n"


def main():
    months = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else 12
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=round(months * 30.44))).isoformat()
    left_before = (today - datetime.timedelta(days=548)).isoformat()  # 18 months
    here = Path(__file__).resolve().parent
    bib = (here / "papers.bib").read_text(encoding="utf-8")
    ignored = (here / "ignored.txt").read_text(encoding="utf-8").lower()
    known = {d.lower().rstrip(".") for d in re.findall(r"10\.\d{4,9}/[^\s\"{},]+", bib + "\n" + ignored)}
    titles = {fold(t) for t in re.findall(r"\btitle\s*=\s*[{\"](.+?)[}\"]\s*,?\s*$", bib, re.M | re.I)}
    with open(here / "people.csv", encoding="utf-8-sig", newline="") as f:
        people = [{k: (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]

    found, unsure, failed, elsewhere = {}, {}, [], set()
    for person in people:
        name, orcid, ends = person.get("name", ""), person.get("orcid", ""), person.get("ends", "")
        if not name or (ends and ends < left_before):
            continue
        searches = [{"query.author": name, "query.affiliation": "Mullard Space Science Laboratory",
                     "filter": f"from-pub-date:{since}", "rows": 100}]
        if orcid:
            searches.insert(0, {"filter": f"orcid:{orcid},from-pub-date:{since}", "rows": 200})
        for params in searches:
            try:
                items = get(params)
            except Exception as e:
                print(f"Could not search for {name}: {e}")
                failed.append(name)
                continue
            for item in items:
                doi = item["DOI"].lower()
                if not item.get("title") or doi in known or fold(clean(item["title"][0])) in titles:
                    continue
                author = find_person(item, name, orcid)
                if author:
                    {"yes": found, "unknown": unsure}.get(verdict(author), {})[doi] = item
                    if verdict(author) == "no":
                        elsewhere.add(doi)
    unsure = {d: i for d, i in unsure.items() if d not in found}
    elsewhere -= set(found) | set(unsure)

    if found:
        text = bib.rstrip() + "\n\n" + "\n".join(bibtex(i, "yes") for i in found.values())
        (here / "papers.bib").write_text(text.lstrip(), encoding="utf-8")
    show = lambda g: "".join(f"- {clean(i['title'][0])} (https://doi.org/{d})\n" for d, i in g.items())
    s = f"Papers published since {since}.\n\n**Added to papers.bib: {len(found)}**\n{show(found)}"
    if unsure:
        s += f"\n**Not added, affiliation not recorded: {len(unsure)}**\n{show(unsure)}"
        s += "\nAdd the ones that are ours to papers.bib, and put the others in ignored.txt.\n"
    if elsewhere:
        s += f"\nLeft out because they list another affiliation: {len(elsewhere)}\n"
    if failed:
        s += f"\n**Some searches failed, so this may be incomplete:** {', '.join(sorted(set(failed)))}\n"
    (here / "summary.md").write_text(s, encoding="utf-8")
    print(s)
    if failed and not found and not unsure:
        sys.exit(1)


if __name__ == "__main__":
    main()
