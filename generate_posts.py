import os
import json
import time
import requests
from google import genai
from pydantic import BaseModel

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
SHEET_WEBHOOK = os.environ["SHEET_WEBHOOK_URL"]

class HistoryPost(BaseModel):
    topic: str
    caption: str
    hashtags: str
    image_prompt: str

prompt = """
Generate 6 unique, fascinating, and lesser-known historical events or stories for an English Facebook page about history.
Rules for each item:
1. topic: Short title of the event/story.
2. caption: Engaging storytelling post in English (120-160 words) with a strong hook at the beginning and a thought-provoking question at the end to encourage comments.
3. hashtags: Always include #HistoryFacts #WorldHistory #UntoldHistory plus 3 relevant topic-specific hashtags (as a single string).
4. image_prompt: Detailed cinematic historical scene description in English for an AI image generator. No text, letters, or watermarks in the image.
"""

MODELS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
]

response = None
for model_name in MODELS:
    for attempt in range(1, 4):
        try:
            print(f"Trying {model_name} (attempt {attempt})")
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": list[HistoryPost],
                },
            )
            break
        except Exception as e:
            print(f"{model_name} attempt {attempt} failed: {e}")
            time.sleep(15 * attempt)
    if response is not None:
        break

if response is None:
    raise RuntimeError("All Gemini models failed")

posts_data = json.loads(response.text)

res = requests.post(SHEET_WEBHOOK, json={
    "action": "add_batch",
    "posts": posts_data
})
print("Saved to Google Sheet:", res.text)
