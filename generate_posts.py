"""Write a batch of posts with Gemini and add them to the Google Sheet queue."""
import os
import time

from google import genai
from pydantic import BaseModel, Field, TypeAdapter

from sheet import call_sheet

POSTS_PER_BATCH = 6
ATTEMPTS_PER_MODEL = 3
GEMINI_TIMEOUT_MS = 120_000

# Tried in order. The Flash-Lite models are usually less busy, so they are the fallback.
MODELS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

PROMPT = f"""
Generate {POSTS_PER_BATCH} unique, fascinating, and lesser-known historical events or stories for an English Facebook page about history.
Only state facts you are confident about. Never invent quotes, numbers or names.
Rules for each item:
1. topic: Short title of the event/story.
2. caption: Engaging storytelling post in English (120-160 words) with a strong hook at the beginning and a thought-provoking question at the end to encourage comments.
3. hashtags: Always include #HistoryFacts #WorldHistory #UntoldHistory plus 3 relevant topic-specific hashtags (as a single string).
4. image_prompt: Detailed cinematic historical scene description in English for an AI image generator. No text, letters, or watermarks in the image.
"""


class HistoryPost(BaseModel):
    topic: str = Field(min_length=1)
    caption: str = Field(min_length=1)
    hashtags: str
    image_prompt: str = Field(min_length=1)


POSTS = TypeAdapter(list[HistoryPost])


def generate_posts(client):
    for model in MODELS:
        for attempt in range(1, ATTEMPTS_PER_MODEL + 1):
            print(f"Trying {model} (attempt {attempt})")
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=PROMPT,
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": list[HistoryPost],
                    },
                )
                posts = POSTS.validate_json(response.text or "")
                if not posts:
                    raise ValueError("Gemini returned no posts")
                return posts
            except Exception as e:
                print(f"{model} attempt {attempt} failed: {e}")
                if getattr(e, "code", None) == 404:
                    break  # the model is retired, retrying will not help
                if attempt < ATTEMPTS_PER_MODEL:
                    time.sleep(30 * attempt)
    raise RuntimeError("All Gemini models failed")


def main():
    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options={"timeout": GEMINI_TIMEOUT_MS},
    )
    posts = generate_posts(client)
    call_sheet("add_batch", posts=[post.model_dump() for post in posts])
    print(f"Added {len(posts)} posts to the queue")


if __name__ == "__main__":
    main()
