"""Offline tests. All network calls are faked."""
import base64
import contextlib
import io
import os
import pathlib
import sys
import unittest
from unittest import mock

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import generate_posts  # noqa: E402
import publish_post  # noqa: E402

ENV = {
    "SHEET_WEBHOOK_URL": "https://sheet.example/SECRETURL",
    "FB_PAGE_ID": "1",
    "FB_ACCESS_TOKEN": "SECRETTOKEN",
    "CF_ACCOUNT_ID": "acc",
    "CF_API_TOKEN": "cf",
}
POST = {"topic": "T", "caption": "C", "hashtags": "#h", "image_prompt": "p"}


def reply(body, status=200, content_type="application/json"):
    response = requests.Response()
    response.status_code = status
    response.headers["Content-Type"] = content_type
    response._content = body if isinstance(body, bytes) else requests.compat.json.dumps(body).encode()
    return response


class FakeWeb:
    """Stands in for the sheet, Cloudflare and Facebook."""

    def __init__(self):
        self.queue = [dict(POST)]
        self.token = reply({"id": "1"})
        self.image = reply({"success": True, "result": {"image": base64.b64encode(b"img").decode()}})
        self.facebook = reply({"id": "9", "post_id": "1_9"})
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return self.answer(self.token)

    def post(self, url, **kwargs):
        self.urls.append(url)
        if "sheet.example" in url:
            data = kwargs["json"]
            if data["action"] == "add_batch":
                self.queue += data["posts"]
                return reply({"status": "added"})
            return reply({"found": True, **self.queue.pop(0)} if self.queue else {"found": False})
        return self.answer(self.image if "cloudflare" in url else self.facebook)

    @staticmethod
    def answer(value):
        if isinstance(value, Exception):
            raise value
        return value


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.web = FakeWeb()
        self.env = dict(ENV)
        for patch in (mock.patch("requests.get", self.web.get),
                      mock.patch("requests.post", self.web.post),
                      mock.patch("time.sleep")):
            patch.start()
            self.addCleanup(patch.stop)

    def run_main(self):
        """Return (error, printed output)."""
        output = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(output):
            try:
                publish_post.main()
            except Exception as e:
                return e, output.getvalue()
        return None, output.getvalue()

    def test_success(self):
        error, output = self.run_main()
        self.assertIsNone(error)
        self.assertIn("1_9", output)
        self.assertEqual(self.web.queue, [])

    def test_empty_queue_is_not_an_error(self):
        self.web.queue = []
        self.assertIsNone(self.run_main()[0])

    def test_bad_token_leaves_queue_alone(self):
        self.web.token = reply({"error": {"message": "session invalidated"}}, 400)
        self.assertIn("session invalidated", str(self.run_main()[0]))
        self.assertEqual(self.web.queue, [POST])
        self.assertFalse(any("sheet" in url for url in self.web.urls))

    def test_user_token_leaves_queue_alone(self):
        self.web.token = reply({"id": "someone else"})
        self.assertIn("not the Page token", str(self.run_main()[0]))
        self.assertEqual(self.web.queue, [POST])

    def test_missing_secret_leaves_queue_alone(self):
        for name in ("FB_PAGE_ID", "FB_ACCESS_TOKEN", "CF_ACCOUNT_ID", "CF_API_TOKEN"):
            with self.subTest(name=name):
                self.env = dict(ENV, **{name: ""})
                self.assertIn(f"{name} is not set", str(self.run_main()[0]))
                self.assertEqual(self.web.urls, [])

    def test_broken_row_is_not_requeued(self):
        self.web.queue = [dict(POST, image_prompt="")]
        self.assertIn("image_prompt", str(self.run_main()[0]))
        self.assertEqual(self.web.queue, [])

    def test_image_failure_requeues(self):
        self.web.image = reply({"errors": "quota"}, 429)
        self.assertIsNotNone(self.run_main()[0])
        self.assertEqual(self.web.queue, [POST])

    def test_facebook_refusal_requeues(self):
        self.web.facebook = reply({"error": {"code": 100}}, 400)
        self.assertIsNotNone(self.run_main()[0])
        self.assertEqual(self.web.queue, [POST])

    def test_unclear_answers_do_not_requeue(self):
        for answer in (requests.Timeout("t"), reply({"error": {}}, 500), reply(b"<html>", 200)):
            with self.subTest(answer=answer):
                self.web.queue = [dict(POST)]
                self.web.facebook = answer
                self.assertIn("may be live", str(self.run_main()[0]))
                self.assertEqual(self.web.queue, [])

    def test_secrets_stay_out_of_errors(self):
        self.web.token = requests.ConnectionError("url?access_token=SECRETTOKEN")
        error, output = self.run_main()
        self.assertNotIn("SECRET", str(error) + output)
        self.assertTrue(error.__suppress_context__)


class GenerateTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch("time.sleep")
        self.sleep = patch.start()
        self.addCleanup(patch.stop)

    def generate(self, *answers):
        client = mock.Mock()
        client.models.generate_content.side_effect = answers
        with contextlib.redirect_stdout(io.StringIO()):
            posts = generate_posts.generate_posts(client)
        return posts, [call.kwargs["model"] for call in client.models.generate_content.call_args_list]

    def good(self):
        return mock.Mock(text=requests.compat.json.dumps([POST]))

    def test_broken_answer_is_retried(self):
        posts, _ = self.generate(mock.Mock(text=None), mock.Mock(text="[]"), self.good())
        self.assertEqual(posts[0].topic, "T")

    def test_retired_model_is_skipped(self):
        gone = Exception("gone")
        gone.code = 404
        _, models = self.generate(gone, self.good())
        self.assertEqual(models, generate_posts.MODELS[:2])
        self.sleep.assert_not_called()

    def run_main(self, sheet_reply):
        client = mock.Mock()
        client.models.generate_content.return_value = self.good()
        with mock.patch.dict(os.environ, dict(ENV, GEMINI_API_KEY="k")), \
                mock.patch("google.genai.Client", return_value=client), \
                mock.patch("requests.post", return_value=sheet_reply) as post, \
                contextlib.redirect_stdout(io.StringIO()):
            generate_posts.main()
        return post.call_args.kwargs["json"]

    def test_posts_are_sent_to_the_sheet(self):
        self.assertEqual(self.run_main(reply({"status": "added"})), {"action": "add_batch", "posts": [POST]})

    def test_failed_save_fails_the_run(self):
        for bad in (reply(b"<html>", 200, "text/html"), reply({"error": "boom"}),
                    reply({"status": "error"}), reply({}, 500)):
            with self.subTest(body=bad.content), self.assertRaises(RuntimeError):
                self.run_main(bad)


if __name__ == "__main__":
    unittest.main()
