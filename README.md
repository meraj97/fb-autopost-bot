# FB Autopost Bot

An automated Facebook Page poster for history content. It uses **GitHub Actions** as the scheduler, **Gemini** to write the posts, a **Google Sheet** as the post queue, **Cloudflare Workers AI** (FLUX.1 schnell) to generate images, and the **Facebook Graph API** to publish.

## How it works

```
 Gemini API ──► generate_posts.py ──► Google Sheet (queue)
                                            │
                                            ▼
 Facebook Page ◄── publish_post.py ◄── get_next (Apps Script webhook)
                         │
                         └──► Cloudflare Workers AI (image from image_prompt)
```

1. **Generate** (`generate_posts.py`): asks Gemini for 6 lesser-known historical stories (topic, caption, hashtags, image prompt) and saves them to the Google Sheet via a webhook. It tries several Gemini models in order and falls back if one is overloaded or too slow.
2. **Publish** (`publish_post.py`): checks the Page token, takes one pending post from the sheet, generates an image from its `image_prompt` with Cloudflare Workers AI, and posts the image with the caption to the Facebook Page. If the image fails or Facebook refuses the post, the post goes back to the queue. If Facebook gives no clear answer, it does not go back, because the post may already be live.

Posts are published without a human review. AI can get historical facts wrong, so check the queue in the sheet regularly.

## Schedule

Defined in `.github/workflows/automation.yml` (times in Bangladesh time, BDT = UTC+6):

| Job | Cron (UTC) | BDT | What it does |
|---|---|---|---|
| Generate | `30 3 * * *` | 9:30 AM daily | Creates 6 new posts |
| Generate (backup) | `30 6 * * *` | 12:30 PM daily | Backup run, skipped if today's posts were already created |
| Publish | `0 4,8,12,16,20,0 * * *` | 10AM, 2PM, 6PM, 10PM, 2AM, 6AM | Publishes 1 post per run |

The workflow can also be started manually from **Actions → Run workflow** and choosing `generate`, `publish` or `both`. `publish` and `both` post to the live Page.

> GitHub's scheduled runs can be delayed by several minutes, and GitHub disables scheduled workflows on repositories with no activity for 60 days.

## Setup

### 1. Google Sheet + Apps Script webhook

Create a Google Sheet and an Apps Script web app that accepts POST requests. The body is JSON with an `action` field, for example `{ "action": "get_next" }`:

- `add_batch`: receives `{ "action": "add_batch", "posts": [ {topic, caption, hashtags, image_prompt}, ... ] }` and appends them as pending rows. Returns `{ "status": "added" }`.
- `get_next`: returns the next pending post as `{ "found": true, "caption": "...", "hashtags": "...", "image_prompt": "..." }` (or `{ "found": false }`) and marks it as used. Including `topic` is optional; it is kept if a post has to go back to the queue.

Reply with JSON through `ContentService`. To report a problem, return `{ "error": "..." }`.

Deploy it as a web app (**Execute as: Me**, **Who has access: Anyone**) and copy the URL. Anyone who has this URL can add posts, which are then published to your Page, or empty the queue, so treat it like a password. The Apps Script code is not part of this repository.

### 2. Facebook Page token

You need a **Page Access Token** (not a User token) with these permissions:

- `pages_show_list`
- `pages_read_engagement`
- `pages_manage_posts`

Generate a long-lived User token, then exchange it for a Page token via `/me/accounts`. A Page token obtained this way does not expire. Verify it in the [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/): type should be **Page** and expiry **Never**.

### 3. Cloudflare Workers AI

In the [Cloudflare dashboard](https://dash.cloudflare.com), open **Workers AI → Use REST API**, create a Workers AI API token, and copy the token and the Account ID. The free plan has a daily allocation that is enough for this schedule.

### 4. GitHub Secrets

Go to **Settings → Secrets and variables → Actions** and add:

| Secret | Description |
|---|---|
| `GEMINI_API_KEY` | Google AI Studio API key |
| `SHEET_WEBHOOK_URL` | Apps Script web app URL |
| `FB_PAGE_ID` | Facebook Page ID |
| `FB_ACCESS_TOKEN` | Page Access Token from step 2 |
| `CF_ACCOUNT_ID` | Cloudflare Account ID from step 3 |
| `CF_API_TOKEN` | Cloudflare Workers AI API token from step 3 |

**Never commit tokens or keys to the repo.** Keep them in GitHub Secrets only.

### 5. Run it

Push the repo, then open **Actions → Facebook History Auto Poster → Run workflow**. Run `generate` first and check the rows in the sheet, then run `publish`.

## Project structure

```
.
├── .github/workflows/automation.yml   # schedules and job steps
├── generate_posts.py                  # Gemini → Google Sheet
├── publish_post.py                    # Google Sheet → Cloudflare Workers AI → Facebook
├── sheet.py                           # Google Sheet webhook client used by both scripts
├── requirements.txt                   # pinned dependencies
└── tests/test_bot.py                  # offline tests
```

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `503 UNAVAILABLE` in generate step | Gemini is overloaded. The script retries and falls back to other models; if all fail, re-run later. |
| `404 NOT_FOUND` for a model | That model name is retired. Update the `MODELS` list in `generate_posts.py`. |
| `Facebook rejected FB_ACCESS_TOKEN` | The token is not a Page token, has expired, or was invalidated (password change, or the app was removed from the account). Create a new one with step 2. |
| `Cloudflare attempt ... failed` | Wrong token or Account ID (401/403), or the free daily allocation is used up. |
| `did not return JSON` | The Apps Script web app crashed, or its access is not set to **Anyone**. |
| `post may be live` | Facebook timed out. Check the Page before adding the post again. |
| `... is not set`, `MissingSchema`, or `No API key was provided` | A secret is missing, or its name does not match the `env:` block in the workflow. |
| `is not the Page token` | `FB_ACCESS_TOKEN` is a User token or belongs to another Page. |
| Publish step skipped | Normal for generate runs, including a manual run with `generate`. |

## Tech stack

- Python 3.11
- [`google-genai`](https://pypi.org/project/google-genai/), `pydantic`, `requests`
- GitHub Actions
- Google Apps Script (Sheets webhook)
- Cloudflare Workers AI (`flux-1-schnell`)
- Facebook Graph API v26.0

## Tests

```
pip install -r requirements.txt
python -m unittest discover -s tests
```

The tests use fake responses. They never call Gemini, Cloudflare, the sheet or Facebook.

## Author

[meraj97](https://github.com/meraj97)
