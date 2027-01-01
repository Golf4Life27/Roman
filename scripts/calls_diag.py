"""Read-only (Jan 1): what Google's voice service answers. Makes and uploads nothing."""
import os, re, requests
k = os.environ.get("GOOGLE_TTS_API_KEY", "").strip()
def show(name, r):
    t = r.text.replace(k, "[key]") if k else r.text
    print("==", name, r.status_code, re.sub(r"AIza[\w-]+", "[key]", t)[:1500] if r.status_code != 200 else "OK")
print("key set:", bool(k))
b = "https://texttospeech.googleapis.com/v1/"
show("voices list", requests.get(b + "voices", params={"key": k, "languageCode": "en-US"}, timeout=30))
for v in ("en-US-Chirp3-HD-Charon", "en-US-Neural2-D", "en-US-Standard-D"):
    show("speak " + v, requests.post(b + "text:synthesize", params={"key": k}, timeout=30, json={
        "input": {"text": "Space."}, "voice": {"languageCode": "en-US", "name": v}, "audioConfig": {"audioEncoding": "LINEAR16"}}))
show("youtube with the same key", requests.get("https://www.googleapis.com/youtube/v3/videos", params={"key": k, "part": "id", "id": "0mcEsL-vC7w"}, timeout=30))
