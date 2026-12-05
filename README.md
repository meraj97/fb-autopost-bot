# FB Autopost Bot

An automated Facebook Page poster for history content. It uses **GitHub Actions** as the scheduler, **Gemini** to write the posts, a **Google Sheet** as the post queue, **Pollinations** to generate images, and the **Facebook Graph API** to publish.

## How it works

```
 Gemini API ──► generate_posts.py ──► Google Sheet (queue)
                                            │
                                            ▼
 Facebook Page ◄── publish_post.py ◄── get_next (Apps Script webhook)
                         │
                         └──► Pollinations (image from image_prompt)
```

1. **Generate** (`generate_posts.py`): asks Gemini for 6 lesser-known historical stories (topic, caption, hashtags, image prompt) and saves them to the Google Sheet via a webhook. It tries several Gemini models in order and falls back if one is overloaded.
2. **Publish** (`publish_post.py`): takes one pending post from the sheet, generates an image from its `image_prompt`, and posts the image with the caption to the Facebook Page.

## Schedule

Defined in `.github/workflows/automation.yml` (times in Bangladesh time, BDT = UTC+6):

| Job | Cron (UTC) | BDT | What it does |
|---|---|---|---|
| Generate | `30 3 * * *` | 9:30 AM daily | Creates 6 new posts |
| Generate (backup) | `30 6 * * *` | 12:30 PM daily | Backup run in case the first one fails |
| Publish | `0 4,8,12,16,20,0 * * *` | 10AM, 2PM, 6PM, 10PM, 2AM, 6AM | Publishes 1 post per run |

The workflow can also be started manually from **Actions → Run workflow** (this runs both generate and publish).

> GitHub's scheduled runs can be delayed by several minutes, and GitHub disables scheduled workflows on repositories with no activity for 60 days.

## Setup

### 1. Google Sheet + Apps Script webhook

Create a Google Sheet and an Apps Script web app that accepts POST requests with these actions:

- `add_batch`: receives `{ "posts": [ {topic, caption, hashtags, image_prompt}, ... ] }` and appends them as pending rows.
- `get_next`: returns the next pending post as `{ "found": true, "caption": "...", "hashtags": "...", "image_prompt": "..." }` (or `{ "found": false }`) and marks it as used.

Deploy it as a web app and copy the URL.

### 2. Facebook Page token

You need a **Page Access Token** (not a User token) with these permissions:

- `pages_show_list`
- `pages_read_engagement`
- `pages_manage_posts`

Generate a long-lived User token, then exchange it for a Page token via `/me/accounts`. A Page token obtained this way does not expire. Verify it in the [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/): type should be **Page** and expiry **Never**.

### 3. GitHub Secrets

Go to **Settings → Secrets and variables → Actions** and add:

| Secret | Description |
|---|---|
| `GEMINI_API_KEY` | Google AI Studio API key |
| `SHEET_WEBHOOK_URL` | Apps Script web app URL |
| `FB_PAGE_ID` | Facebook Page ID |
| `FB_ACCESS_TOKEN` | Page Access Token from step 2 |
| `POLLINATIONS_KEY` | Pollinations API key (removes the watermark; optional but recommended) |

**Never commit tokens or keys to the repo.** Keep them in GitHub Secrets only.

### 4. Run it

Push the repo, then open **Actions → Facebook History Auto Poster → Run workflow** to test.

## Project structure

```
.
├── .github/workflows/automation.yml   # schedules and job steps
├── generate_posts.py                  # Gemini → Google Sheet
└── publish_post.py                    # Google Sheet → Pollinations → Facebook
```

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `503 UNAVAILABLE` in generate step | Gemini is overloaded. The script retries and falls back to other models; if all fail, re-run later. |
| `404 NOT_FOUND` for a model | That model name is retired. Update the `MODELS` list in `generate_posts.py`. |
| Facebook `OAuthException` / code 190 | `FB_ACCESS_TOKEN` is not a Page token, expired, or missing permissions. |
| Watermark on images | `POLLINATIONS_KEY` missing or not accepted. Check the publish step log. |
| `KeyError` for an env var | A secret is missing, or its name does not match the `env:` block in the workflow. |
| Publish step skipped | The run was triggered by a schedule that does not match the publish cron. |

## Tech stack

- Python 3.11
- [`google-genai`](https://pypi.org/project/google-genai/), `pydantic`, `requests`
- GitHub Actions
- Google Apps Script (Sheets webhook)
- Pollinations image API
- Facebook Graph API v21.0
