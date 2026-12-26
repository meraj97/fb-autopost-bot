"""Publish one queued post, with a generated image, to the Facebook Page."""
import base64
import os
import time

import requests

from sheet import call_sheet

GRAPH_URL = "https://graph.facebook.com/v26.0"
CLOUDFLARE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
IMAGE_ATTEMPTS = 2
POST_FIELDS = ("caption", "hashtags", "image_prompt")


def env(name):
    # GitHub Actions passes a missing secret as an empty string.
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value


def image_from_cloudflare(prompt):
    """Cloudflare Workers AI (FLUX.1 schnell): free daily allocation, no watermark."""
    response = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{env('CF_ACCOUNT_ID')}/ai/run/{CLOUDFLARE_MODEL}",
        headers={"Authorization": f"Bearer {env('CF_API_TOKEN')}"},
        json={"prompt": prompt, "steps": 4},
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()
    if not data.get("success"):
        raise ValueError(f"Cloudflare error: {data.get('errors')}")
    return base64.b64decode(data["result"]["image"])


def get_image(prompt):
    for attempt in range(1, IMAGE_ATTEMPTS + 1):
        print(f"Image: Cloudflare (attempt {attempt})")
        try:
            return image_from_cloudflare(prompt)
        except Exception as e:
            print(f"Cloudflare attempt {attempt} failed: {e}")
            if attempt < IMAGE_ATTEMPTS:
                time.sleep(10)
    raise RuntimeError("Could not generate an image")


def check_page_token(page_id, token):
    """Fail before a post leaves the queue if the Page token no longer works."""
    try:
        body = requests.get(
            f"{GRAPH_URL}/me",
            params={"fields": "id", "access_token": token},
            timeout=30,
        ).json()
    except (requests.RequestException, ValueError) as e:
        # str(e) can contain the URL, and the URL contains the token
        raise RuntimeError(f"Could not reach Facebook: {type(e).__name__}") from None
    if "error" in body:
        raise RuntimeError(f"Facebook rejected FB_ACCESS_TOKEN: {body['error'].get('message')}")
    if body.get("id") != page_id:
        raise RuntimeError("FB_ACCESS_TOKEN is not the Page token of FB_PAGE_ID")


def requeue(post):
    """get_next already marked the post as used, so add it again for a later run."""
    call_sheet("add_batch", posts=[{key: post.get(key, "") for key in ("topic", *POST_FIELDS)}])
    print("Post returned to the queue")


def publish(page_id, token, caption, image):
    """Return the post id. Raises ValueError only if Facebook definitely refused the post."""
    unknown = "Facebook gave no clear answer, so the post may be live. Check the Page."
    try:
        response = requests.post(
            f"{GRAPH_URL}/{page_id}/photos",
            data={"caption": caption, "access_token": token},
            files={"source": ("post_image.jpg", image, "image/jpeg")},
            timeout=90,
        )
        body = response.json()
    except requests.RequestException as e:
        raise RuntimeError(f"{unknown} ({type(e).__name__})") from None
    if response.status_code >= 500:
        raise RuntimeError(f"{unknown} (HTTP {response.status_code})")
    if "error" in body:
        raise ValueError(f"Facebook API error: {body['error']}")
    return body.get("post_id") or body["id"]


def main():
    # Check everything that can be checked before taking a post off the queue.
    page_id, token = env("FB_PAGE_ID"), env("FB_ACCESS_TOKEN")
    env("CF_ACCOUNT_ID"), env("CF_API_TOKEN")
    check_page_token(page_id, token)

    post = call_sheet("get_next")
    if not post.get("found"):
        print("No pending posts found.")
        return
    missing = [field for field in POST_FIELDS if not post.get(field)]
    if missing:
        # Not requeued: it would fail the same way every time.
        raise RuntimeError(f"Skipped a broken row, missing: {', '.join(missing)}")

    try:
        image = get_image(post["image_prompt"])
    except Exception:
        requeue(post)
        raise

    caption = f"{post['caption']}\n\n{post['hashtags']}"
    try:
        post_id = publish(page_id, token, caption, image)
    except ValueError:
        requeue(post)
        raise
    print("Published to Facebook:", post_id)


if __name__ == "__main__":
    main()
