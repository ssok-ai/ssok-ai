# test_yt_rapidapi.py
import os
import sys
import json
import requests

RAPID_KEY = os.environ.get("RAPIDAPI_KEY_VIDEO_DOWN", "1c78df7b15mshcc3e1c9e3cffe65p19cfa4jsn847362321ed3")
if not RAPID_KEY:
    print("환경변수 RAPIDAPI_KEY_VIDEO_DOWN가 필요합니다.")
    sys.exit(1)

VIDEO_ID = "UxxajLWwzqY"  # 테스트할 유튜브 영상 ID로 변경

endpoint = "https://ytstream-download-youtube-videos.p.rapidapi.com/dl"
headers = {
    "x-rapidapi-key": RAPID_KEY,
    "x-rapidapi-host": "ytstream-download-youtube-videos.p.rapidapi.com",
}

resp = requests.get(endpoint, headers=headers, params={"id": VIDEO_ID}, timeout=20)
resp.raise_for_status()
data = resp.json()
print(json.dumps(data, ensure_ascii=False, indent=2))

# 720p URL 추출
def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)

candidates = []
for obj in walk(data):
    if not isinstance(obj, dict):
        continue
    q = (obj.get("qualityLabel") or obj.get("quality") or "").lower()
    h = obj.get("height")
    url = obj.get("url") or obj.get("signedUrl") or obj.get("download_url")
    if url and ("720p" in q or h == 720 or "=720" in q):
        candidates.append(url)

print("\nFirst 720p URL:", candidates[0] if candidates else "(없음)")