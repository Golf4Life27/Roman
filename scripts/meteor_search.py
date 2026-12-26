"""Read-only: NASA Image Library meteor photos + which meteor pool pictures the ledger has used (Dec 26)."""
import json, sqlite3, urllib.parse, urllib.request
seen = {}
for q in ("milky way night sky", "night sky stars", "star trails", "milky way over", "stars over observatory", "night sky photograph"):
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": q, "media_type": "image"})
    data = json.load(urllib.request.urlopen(url, timeout=60))
    for it in data["collection"]["items"][:100]:
        d = it["data"][0]
        nid = d["nasa_id"]
        if nid in seen:
            continue
        seen[nid] = 1
        print(f"{nid} | {d.get('date_created','')[:10]} | {d.get('photographer') or d.get('secondary_creator') or d.get('center','')} | {d.get('title','')[:80]} | {(d.get('description') or '')[:160].replace(chr(10),' ')}")
