import os
import time
import urllib.parse
import requests

SHEET_WEBHOOK = os.environ["SHEET_WEBHOOK_URL"]
PAGE_ID = os.environ["FB_PAGE_ID"]
ACCESS_TOKEN = os.environ["FB_ACCESS_TOKEN"]
POLLINATIONS_KEY = os.environ.get("POLLINATIONS_KEY", "").strip()

# 1. Google Sheet থেকে ১টি pending post নেওয়া
res = requests.post(SHEET_WEBHOOK, json={"action": "get_next"}, timeout=30).json()

if not res.get("found"):
    print("No pending posts found.")
    exit(0)

caption = res["caption"]
hashtags = res["hashtags"]
image_prompt = res["image_prompt"]

# 2. Pollinations থেকে ছবি ডাউনলোড (key থাকলে watermark ছাড়া)
encoded_prompt = urllib.parse.quote(image_prompt)
image_url = (
    f"https://image.pollinations.ai/prompt/{encoded_prompt}"
    f"?width=1024&height=1024&model=flux&nologo=true"
)

headers = {}
if POLLINATIONS_KEY:
    headers["Authorization"] = f"Bearer {POLLINATIONS_KEY}"
    print("Using Pollinations API key")
else:
    print("No POLLINATIONS_KEY found, using anonymous tier (watermark thakte pare)")

image_bytes = None
for attempt in range(1, 4):
    try:
        img_response = requests.get(image_url, headers=headers, timeout=90)
        img_response.raise_for_status()
        content_type = img_response.headers.get("Content-Type", "")
        if not content_type.startswith("image/"):
            raise ValueError(f"Image na, pelam: {content_type}")
        image_bytes = img_response.content
        break
    except Exception as e:
        print(f"Image attempt {attempt} failed: {e}")
        if attempt < 3:
            time.sleep(20 * attempt)

if image_bytes is None:
    raise RuntimeError("Image download failed after 3 attempts")

# 3. Facebook Page-এ সরাসরি ছবি ও ক্যাপশনসহ পোস্ট করা
fb_url = f"https://graph.facebook.com/v21.0/{PAGE_ID}/photos"
payload = {
    "caption": f"{caption}\n\n{hashtags}",
    "access_token": ACCESS_TOKEN,
}
files = {
    "source": ("post_image.jpg", image_bytes, "image/jpeg")
}

fb_res = requests.post(fb_url, data=payload, files=files, timeout=90).json()
print("Published to Facebook:", fb_res)

if "error" in fb_res:
    raise RuntimeError(f"Facebook API Error: {fb_res['error']}")
