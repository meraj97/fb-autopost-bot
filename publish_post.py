import os
import urllib.parse
import requests

SHEET_WEBHOOK = os.environ["SHEET_WEBHOOK_URL"]
PAGE_ID = os.environ["FB_PAGE_ID"]
ACCESS_TOKEN = os.environ["FB_ACCESS_TOKEN"]

# 1. Google Sheet থেকে ১টি pending post নেওয়া
res = requests.post(SHEET_WEBHOOK, json={"action": "get_next"}, timeout=30).json()

if not res.get("found"):
    print("No pending posts found.")
    exit(0)

caption = res["caption"]
hashtags = res["hashtags"]
image_prompt = res["image_prompt"]

# 2. Free AI Image তৈরি করে ডাউনলোড করা (যাতে Facebook URL timeout না খায়)
encoded_prompt = urllib.parse.quote(image_prompt)
image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true"

img_response = requests.get(image_url, timeout=60)
img_response.raise_for_status()

# 3. Facebook Page-এ সরাসরি ছবি ও ক্যাপশনসহ পোস্ট করা
fb_url = f"https://graph.facebook.com/v21.0/{PAGE_ID}/photos"
payload = {
    "caption": f"{caption}\n\n{hashtags}",
    "access_token": ACCESS_TOKEN
}
files = {
    "source": ("post_image.jpg", img_response.content, "image/jpeg")
}

fb_res = requests.post(fb_url, data=payload, files=files, timeout=60).json()
print("Published to Facebook:", fb_res)

if "error" in fb_res:
    raise RuntimeError(f"Facebook API Error: {fb_res['error']}")
