import os
import time
import base64
import urllib.parse
import requests

SHEET_WEBHOOK = os.environ["SHEET_WEBHOOK_URL"]
PAGE_ID = os.environ["FB_PAGE_ID"]
ACCESS_TOKEN = os.environ["FB_ACCESS_TOKEN"]

CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.environ.get("CF_API_TOKEN", "").strip()
POLLINATIONS_KEY = os.environ.get("POLLINATIONS_KEY", "").strip()


def image_from_cloudflare(prompt):
    """Cloudflare Workers AI (FLUX.1 schnell) - free, watermark nai."""
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
        f"/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )
    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {CF_API_TOKEN}"},
        json={"prompt": prompt, "steps": 4},
        timeout=120,
    )
    r.raise_for_status()
    data = r.json()
    if not data.get("success"):
        raise ValueError(f"Cloudflare error: {data.get('errors')}")
    return base64.b64decode(data["result"]["image"])


def image_from_pollinations(prompt):
    """Fallback."""
    encoded = urllib.parse.quote(prompt)
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width=1024&height=1024&model=flux&nologo=true"
    )
    headers = {}
    if POLLINATIONS_KEY:
        headers["Authorization"] = f"Bearer {POLLINATIONS_KEY}"
    r = requests.get(url, headers=headers, timeout=90)
    r.raise_for_status()
    if not r.headers.get("Content-Type", "").startswith("image/"):
        raise ValueError(f"Image na, pelam: {r.headers.get('Content-Type')}")
    return r.content


def get_image(prompt):
    providers = []
    if CF_ACCOUNT_ID and CF_API_TOKEN:
        providers.append(("Cloudflare", image_from_cloudflare))
    providers.append(("Pollinations", image_from_pollinations))

    for name, fn in providers:
        for attempt in range(1, 3):
            try:
                print(f"Image: {name} (attempt {attempt})")
                return fn(prompt)
            except Exception as e:
                print(f"{name} attempt {attempt} failed: {e}")
                time.sleep(10)
    raise RuntimeError("All image providers failed")


# 1. Google Sheet থেকে ১টি pending post নেওয়া
res = requests.post(SHEET_WEBHOOK, json={"action": "get_next"}, timeout=30).json()

if not res.get("found"):
    print("No pending posts found.")
    exit(0)

caption = res["caption"]
hashtags = res["hashtags"]
image_prompt = res["image_prompt"]

# 2. ছবি তৈরি
image_bytes = get_image(image_prompt)

# 3. Facebook Page-এ পোস্ট
fb_url = f"https://graph.facebook.com/v21.0/{PAGE_ID}/photos"
payload = {
    "caption": f"{caption}\n\n{hashtags}",
    "access_token": ACCESS_TOKEN,
}
files = {"source": ("post_image.jpg", image_bytes, "image/jpeg")}

fb_res = requests.post(fb_url, data=payload, files=files, timeout=90).json()
print("Published to Facebook:", fb_res)

if "error" in fb_res:
    raise RuntimeError(f"Facebook API Error: {fb_res['error']}")
