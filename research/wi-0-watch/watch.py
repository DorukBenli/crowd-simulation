"""Weekly WI-0 literature watch. Reads public arXiv/Crossref metadata into a local log."""

import json
import re
import sqlite3
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
PEOPLE = {
    "Nomad": ["Yidi Wang", "Yunhe Zhang", "Bangchao Deng", "Dingqi Yang", "Pengyang Wang"],
    "CrowdMirage": ["Chunhua Chen", "Yuxin Yang", "Hao Yuan", "Longbiao Chen",
                    "Leye Wang", "Bingqing Qu", "Dingqi Yang"],
    "Gen-C": ["Andreas Panayiotou", "Panayiotis Charalambous", "Ioannis Karamouzas"],
}
NAMES = sorted({name for names in PEOPLE.values() for name in names})
TOPICS = {
    "campus sensing": ('"Wi-Fi" OR all:WiFi OR all:campus', "crowd WiFi campus mobility"),
    "mobility transfer": ('"transfer" OR all:"zero-shot"', "indoor campus mobility transfer"),
    "crowd retargeting": ('"retargeting" OR all:"retarget" OR all:"re-targeting"', "crowd retargeting"),
}
LIMIT = 100


def norm(s):
    plain = unicodedata.normalize("NFKD", s.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))))


def topic_matches(title, abstract):
    text = " " + norm(title + " " + re.sub("<[^>]+>", " ", abstract)) + " "
    crowd = " crowd" in text
    campus = " campus" in text
    wifi = any(tag in text for tag in (" wifi ", " wi fi ", " wireless lan "))
    mobility = " mobility " in text or " trajectory" in text
    transfer = " transfer" in text or " zero shot " in text
    matched = []
    if crowd and (wifi or campus) or wifi and campus and mobility:
        matched.append("campus sensing")
    if mobility and transfer and (campus or " indoor" in text):
        matched.append("mobility transfer")
    if crowd and (" retarget" in text or " re target" in text):
        matched.append("crowd retargeting")
    return matched


def author_matches(authors):
    actual = {norm(name) for name in authors}
    return [name for name in NAMES if norm(name) in actual]


def read_url(base, params):
    url = base + "?" + urlencode(params)
    req = Request(url, headers={"User-Agent": "Sabanci-WI0-literature-watch/1.0"})
    with urlopen(req, timeout=30) as response:
        return response.read()


def crossref(query, author, since, until):
    params = {"query.author" if author else "query.title": query, "rows": LIMIT,
              "filter": f"from-created-date:{since},until-created-date:{until}",
              "select": "title,author,DOI,abstract,published"}
    data = json.loads(read_url("https://api.crossref.org/works", params))["message"]
    records = []
    for item in data["items"]:
        title = " ".join(item.get("title", []))
        authors = [" ".join(filter(None, [a.get("given"), a.get("family")]))
                   for a in item.get("author", [])]
        year = item.get("published", {}).get("date-parts", [[]])[0]
        doi = item.get("DOI", "")
        if doi and title:
            records.append((title, authors, item.get("abstract", ""), "-".join(map(str, year)),
                            "https://doi.org/" + doi))
    return records, data["total-results"], len(data["items"])


def arxiv(query, since, until):
    start = since.strftime("%Y%m%d") + "0000"
    end = until.strftime("%Y%m%d") + "2359"
    params = {"search_query": f"({query}) AND submittedDate:[{start} TO {end}]",
              "start": 0, "max_results": LIMIT, "sortBy": "submittedDate", "sortOrder": "descending"}
    body = ET.fromstring(read_url("https://export.arxiv.org/api/query", params))
    atom = "{http://www.w3.org/2005/Atom}"
    entries = body.findall(f"{atom}entry")
    total = body.findtext("{http://a9.com/-/spec/opensearch/1.1/}totalResults")
    records = []
    for entry in entries:
        title = " ".join(entry.findtext(atom + "title", "").split())
        if title.casefold() == "error":
            raise ValueError(entry.findtext(atom + "summary", "arXiv query error"))
        authors = [a.findtext(atom + "name", "") for a in entry.findall(atom + "author")]
        records.append((title, authors, entry.findtext(atom + "summary", ""),
                        entry.findtext(atom + "published", "")[:10],
                        entry.findtext(atom + "id", "").replace("http://", "https://", 1)))
    return records, int(total), len(entries)


def searches():
    cats = "(cat:cs.GR OR cat:cs.LG OR cat:cs.SI OR cat:cs.CY)"
    for label, (expression, text) in TOPICS.items():
        stem = 'all:mobility AND (all:indoor OR all:campus)' if label == "mobility transfer" else "all:crowd"
        yield "arXiv " + label, "arxiv", f"{cats} AND {stem} AND (all:{expression})", False
        yield "Crossref " + label, "crossref", text, False
    for group, names in PEOPLE.items():
        author_query = " OR ".join('au:"' + name + '"' for name in names)
        yield "arXiv authors " + group, "arxiv", author_query, True
    for name in NAMES:
        yield "Crossref author " + name, "crossref", name, True


def save_run(db, when, log, hits):
    """Commit candidate deduplication, coverage and per-run results as one transaction."""
    fresh = []
    with db:
        for title_key, candidate in sorted(hits.items()):
            cursor = db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (title_key, when))
            if cursor.rowcount:
                fresh.append(candidate)
        report = {"time_utc": when, "new_candidate_count": len(fresh),
                  "queries": log, "new_candidates": fresh}
        db.execute("INSERT INTO runs VALUES (?, ?)", (when, json.dumps(report, ensure_ascii=False)))
    return report


def restore_exports(db, folder):
    """Keep prior first sightings when the text logs are copied to a fresh checkout."""
    if db.execute("SELECT 1 FROM runs LIMIT 1").fetchone():
        return
    with db:
        for path in sorted(folder.glob("*.json")):
            report = json.loads(path.read_text(encoding="utf-8"))
            when = report["time_utc"]
            for paper in report["new_candidates"]:
                key = norm(paper["title"]) or paper["links"][0]
                db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (key, when))
            db.execute("INSERT OR IGNORE INTO runs VALUES (?, ?)", (when, json.dumps(report)))


def main():
    today = datetime.now(timezone.utc).date()
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    log, hits = [], {}
    folder = HERE / "runs"
    folder.mkdir(exist_ok=True)
    with sqlite3.connect(HERE / "watch.sqlite3", timeout=30) as db:
        db.execute("CREATE TABLE IF NOT EXISTS seen (title TEXT PRIMARY KEY, first_seen TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS runs (time TEXT PRIMARY KEY, report TEXT)")
        restore_exports(db, folder)
        last_success = {}
        for data, in db.execute("SELECT report FROM runs ORDER BY time"):
            for row in json.loads(data)["queries"]:
                if row["status"] == "ok":
                    last_success[row["name"]] = date.fromisoformat(row["until"])
        last_arxiv = 0
        for name, source, query, author in searches():
            since = last_success.get(name, today - timedelta(days=21)) - timedelta(days=7)
            info = {"name": name, "query": query, "since": str(since), "until": str(today)}
            try:
                if source == "arxiv":
                    time.sleep(max(0, 3.1 - (time.monotonic() - last_arxiv)))
                    last_arxiv = time.monotonic()
                    records, total, read = arxiv(query, since, today)
                else:
                    records, total, read = crossref(query, author, since, today)
                matched = 0
                for title, authors, abstract, published, url in records:
                    topics = topic_matches(title, abstract)
                    names = author_matches(authors)
                    relevant = names if author else topics
                    if source == "crossref" and author:
                        relevant = query in names
                    if not relevant:
                        continue
                    matched += 1
                    key = norm(title) or url
                    paper = hits.setdefault(key, {"title": title, "authors": authors, "published": published,
                                                  "links": [], "matched_topics": topics, "watched_authors": names})
                    if url not in paper["links"]:
                        paper["links"].append(url)
                info.update(status="ok", available=total, inspected=read, candidate_matches=matched,
                            query_cap_reached=total > read)
            except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError, KeyError, ET.ParseError) as error:
                info.update(status="failed", error=str(error))
            log.append(info)
            if sys.stdout:
                print(f"{name}: {info['status']}, {info.get('candidate_matches', 0)} candidates", flush=True)
        report = save_run(db, now, log, hits)
    target = folder / (now.replace(":", "-").replace("+00-00", "Z") + ".json")
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    failed = sum(row["status"] == "failed" for row in log)
    print(f"{len(log)} queries, {failed} failures, {report['new_candidate_count']} new candidates. {target}")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
