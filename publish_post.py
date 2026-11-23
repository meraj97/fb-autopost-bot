import os
import urllib.parse
import requests

SHEET_WEBHOOK = os.environ["SHEET_WEBHOOK_URL"]
PAGE_ID = os.environ["FB_PAGE_ID"]
ACCESS_TOKEN = os.environ["FB_ACCESS_TOKEN"]

# 1. Google Sheet theke 1ta pending post neya
res = requests.post(SHEET_WEBHOOK, json={"action": "get_next"}).json()

if not res.get("found"):
    print("No pending posts found.")
    exit(0)

caption = res["caption"]
hashtags = res["hashtags"]
image_prompt = res["image_prompt"]

# 2. Free AI Image URL তৈরি করা
encoded_prompt = urllib.parse.quote(image_prompt)
image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true"

# 3. Facebook Page-e ছবি ও ক্যাপশনসহ পোস্ট করা
fb_url = f"https://graph.facebook.com/v21.0/{PAGE_ID}/photos"
payload = {
    "url": image_url,
    "caption": f"{caption}\n\n{hashtags}",
    "access_token": ACCESS_TOKEN
}

fb_res = requests.post(fb_url, data=payload).json()
print("Published to Facebook:", fb_res)
