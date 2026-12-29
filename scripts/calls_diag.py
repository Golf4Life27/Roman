"""Read-only (Dec 29): how deep the ESA archive categories really are. Uploads nothing."""
import re
import time
import requests

s = requests.Session()
s.headers["User-Agent"] = "romanfeed-diag"
for base, cats in (("https://esahubble.org", ["galaxies", "cosmology", "nebulae"]), ("https://esawebb.org", ["galaxies", "nebulae"])):
    for c in cats:
        seen, page = set(), 1
        while page <= 40:
            url = f"{base}/images/archive/category/{c}/json/" + (f"page/{page}/" if page > 1 else "")
            t = time.time()
            for attempt in range(3):
                try:
                    r = s.get(url, timeout=60)
                    code = r.status_code
                    data = r.json() if code == 200 else None
                    break
                except Exception as e:  # noqa: BLE001
                    code, data = f"error {type(e).__name__}", None
            dt = time.time() - t
            if not isinstance(data, list) or not data:
                print(f"{base} {c} page {page}: stop ({code}, {dt:.0f}s, attempts {attempt + 1})")
                break
            new = {d.get('ID') for d in data} - seen
            if not new:
                print(f"{base} {c} page {page}: repeat page, stop")
                break
            seen |= new
            if page <= 4 or page % 10 == 0:
                print(f"{base} {c} page {page}: {len(data)} records, {dt:.0f}s, attempts {attempt + 1}")
            page += 1
        print(f"== {base} {c}: {len(seen)} images over {page - 1} pages")
r = s.get("https://esawebb.org/images/archive/category/", timeout=60)
print("webb category index", r.status_code, sorted(set(re.findall(r"/images/archive/category/([a-z0-9_-]+)/", r.text))))
