"""Read-only: NASA Image Library meteor photos + which meteor pool pictures the ledger has used (Dec 26)."""
import json, sqlite3, urllib.parse, urllib.request
seen = {}
for q in ("meteor shower", "perseid meteor", "meteor streak", "geminid", "quadrantid", "leonid meteor", "meteor night sky"):
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": q, "media_type": "image"})
    data = json.load(urllib.request.urlopen(url, timeout=60))
    for it in data["collection"]["items"][:100]:
        d = it["data"][0]
        nid = d["nasa_id"]
        if nid in seen:
            continue
        seen[nid] = 1
        print(f"{nid} | {d.get('date_created','')[:10]} | {d.get('photographer') or d.get('secondary_creator') or d.get('center','')} | {d.get('title','')[:80]} | {(d.get('description') or '')[:160].replace(chr(10),' ')}")
con = sqlite3.connect("data/state.db")
print("\nUSED nasa: meteor ids in ledger:")
for row in con.execute("select asset_id, video_slug from assets_used where asset_id like 'nasa:NHQ2021081%' or asset_id like 'nasa:NHQ202508%'"):
    print(row)
for row in con.execute("select asset_id, youtube_id, created_at from shorts where asset_id like 'nasa:NHQ2021081%' or asset_id like 'nasa:NHQ202508%'"):
    print("short", row)
