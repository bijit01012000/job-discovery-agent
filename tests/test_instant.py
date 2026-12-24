"""Instant channels (ntfy + per-match email) and their routing. No network.

The property that matters most: no job is ever dropped. A job neither instant
channel takes -- because both failed, or because max_pings_per_day is spent --
must land in the overflow digest in the same run.

    python tests/test_instant.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("SUPABASE_URL", "https://example.invalid")
os.environ.setdefault("SUPABASE_SERVICE_KEY", "test-key")

import notify.run as nr
from notify import email as email_mod
from notify import instant


def job(i: int, score: float = 8.0, **extra) -> dict:
    return {"job_id": i, "title": f"Engineer {i}", "company": "Acme",
            "location": "Bengaluru", "absolute_url": f"https://x.invalid/{i}",
            "fit_score": score, "age_label": "2h", "min_years": 2, "max_years": 4,
            **extra}


def with_env(env: dict, fn):
    saved = {k: os.environ.get(k) for k in env}
    try:
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return fn()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


ALL = {"NTFY_TOPIC": "jobagent-test", "RESEND_API_KEY": "re_test",
       "ALERT_EMAIL_TO": "me@example.invalid", "SMTP_USER": "me@example.invalid",
       "SMTP_PASS": "pw", "MATCH_EMAIL_FROM": None,
       "CALLMEBOT_PHONE": None, "CALLMEBOT_APIKEY": None,
       "TELEGRAM_BOT_TOKEN": None, "TELEGRAM_CHAT_ID": None}
NOTHING = {"NTFY_TOPIC": None, "RESEND_API_KEY": None, "SMTP_USER": None,
           "SMTP_PASS": None, "ALERT_EMAIL_TO": None,
           "CALLMEBOT_PHONE": None, "CALLMEBOT_APIKEY": None,
       "TELEGRAM_BOT_TOKEN": None, "TELEGRAM_CHAT_ID": None}


# --- formatting ---------------------------------------------------------------

def test_the_subject_starts_with_the_score_tag_the_gmail_filter_keys_on():
    assert instant.subject(job(1, 8.44)) == "[JOB 8.4] Engineer 1 - Acme (Bengaluru)"
    assert instant.subject({**job(1), "fit_score": None}).startswith("[JOB] ")
    assert len(instant.subject({**job(1), "title": "x" * 400})) <= 180


def test_the_body_carries_what_you_need_to_act_from_the_phone():
    j = job(1, role_family="backend", resume_variant="https://r.invalid/be",
            referrals=[{"full_name": "Asha Rao", "title": "Staff Engineer",
                        "warm": True, "profile_url": "https://p.invalid/asha"}])
    text = instant.format_message(j, "https://dash.invalid/d/s")
    assert text.startswith("8.0 | Engineer 1"), "score must lead"
    assert "Resume: backend -> https://r.invalid/be" in text
    assert "Ask: Asha Rao (Staff Engineer) · warm https://p.invalid/asha" in text
    assert "Apply: https://x.invalid/1" in text
    assert "https://dash.invalid/d/s/j/1" in text
    assert "provisional" not in text


def test_a_provisional_score_and_a_non_ats_source_say_so():
    text = instant.format_message(job(1, provisional=True, source="indeed"))
    assert "provisional" in text and "Source: indeed" in text


def test_the_ntfy_payload_is_json_with_click_and_apply():
    p = with_env(ALL, lambda: instant.ntfy_payload(job(7, 8.5), "https://d.invalid/d/s"))
    assert p["topic"] == "jobagent-test"
    assert p["title"].startswith("[JOB 8.5]")
    assert p["priority"] == 4, "8+ must make a sound"
    assert p["click"] == "https://d.invalid/d/s/j/7"
    assert p["actions"][0]["url"] == "https://x.invalid/7"
    low = with_env(ALL, lambda: instant.ntfy_payload(job(7, 6.9)))
    assert low["priority"] == 3 and low["click"] == "https://x.invalid/7"


def test_the_run_email_leads_with_the_best_score_and_counts_the_rest():
    assert instant.batch_subject([job(1, 9.1), job(2, 7.0), job(3, 6.8)]) == \
        "[JOB 9.1] Engineer 1 - Acme (Bengaluru) (+2 more)"
    assert instant.batch_subject([job(1, 8.0)]) == "[JOB 8.0] Engineer 1 - Acme (Bengaluru)"
    body = instant.batch_body([job(1, 9.1), job(2, 7.0)])
    assert body.index("[1/2] 9.1") < body.index("[2/2] 7.0")


def test_the_match_email_comes_from_resend_not_gmail_when_keyed():
    sent = {}
    real = email_mod.send
    email_mod.send = lambda subject, body, **kw: sent.update(kw, subject=subject) or kw["transport"]
    try:
        via = with_env(ALL, lambda: instant.send_email([job(1)]))
    finally:
        email_mod.send = real
    assert via == "resend" and sent["sender"] == instant.MATCH_EMAIL_FROM
    assert "gmail" not in sent["sender"]


def test_without_resend_the_match_email_still_goes_by_smtp():
    real = email_mod.send
    email_mod.send = lambda subject, body, **kw: kw["transport"]
    try:
        via = with_env({**ALL, "RESEND_API_KEY": None}, lambda: instant.send_email([job(1)]))
    finally:
        email_mod.send = real
    assert via == "smtp"


def test_digests_and_alerts_prefer_smtp_so_a_gmail_from_is_never_sent_via_resend():
    assert with_env(ALL, email_mod.transport) == "smtp"
    assert with_env({**ALL, "SMTP_PASS": None}, email_mod.transport) == "resend"


WHATSAPP = {**ALL, "CALLMEBOT_PHONE": "+910000000000", "CALLMEBOT_APIKEY": "k3y-secret"}


def test_whatsapp_is_the_push_channel_when_set_up():
    assert with_env(WHATSAPP, instant.push_channel) == "whatsapp"
    assert with_env(ALL, instant.push_channel) == "ntfy"
    assert with_env(NOTHING, instant.push_channel) is None
    sent, real = [], instant.whatsapp.send
    instant.whatsapp.send = lambda text, **kw: sent.append(text)
    try:
        with_env(WHATSAPP, lambda: instant.push(job(1, 8.4), "https://d.invalid/d/s"))
        records, digests, pushes, mails = run_main([job(1)], env=WHATSAPP)
    finally:
        instant.whatsapp.send = real
    assert sent[0].startswith("8.4 | Engineer 1") and "Apply: https://x.invalid/1" in sent[0]
    assert (1, "whatsapp", True) in records and not pushes and mails == [[1]]


def test_whatsapp_errors_never_carry_the_number_or_key():
    import requests
    from notify import whatsapp

    class Reply:
        status_code = 200
        text = "ERROR: phone +910000000000 (910000000000) apikey k3y-secret invalid"

    def refuse(url, timeout):
        raise requests.ConnectionError(f"failed: {url}")

    real = whatsapp.requests.get
    try:
        for fake in (lambda url, timeout: Reply(), refuse):
            whatsapp.requests.get = fake
            try:
                with_env(WHATSAPP, lambda: whatsapp.send("hi"))
            except RuntimeError as exc:
                assert "0000000000" not in str(exc) and "k3y" not in str(exc), exc
                assert exc.__cause__ is None
            else:
                raise AssertionError("a rejected send looked successful")
    finally:
        whatsapp.requests.get = real


def test_telegram_comes_first_and_never_leaks_its_token():
    import requests
    from notify import telegram
    env = {**WHATSAPP, "TELEGRAM_BOT_TOKEN": "123:s3cret", "TELEGRAM_CHAT_ID": "42424242"}
    calls = []

    class Reply:
        def __init__(self, code, text=""):
            self.status_code, self.text = code, text

    def refuse(url, **kw):
        raise requests.ConnectionError(f"failed: {url}")

    real = telegram.requests.post
    try:
        telegram.requests.post = lambda url, json, timeout: calls.append(json) or Reply(200)
        records, digests, pushes, mails = run_main([job(1)], env=env)
        assert (1, "telegram", True) in records and not pushes and mails == [[1]]
        assert calls[0]["text"].startswith("8.0 | Engineer 1")
        assert "https://x.invalid/1" not in calls[0]["text"], "the button has the link"
        assert calls[0]["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://x.invalid/1"
        for bad in (refuse, lambda url, **kw: Reply(401, "bot 123:s3cret chat 42424242")):
            telegram.requests.post = bad
            try:
                with_env(env, lambda: telegram.send("hi"))
            except RuntimeError as exc:
                assert "s3cret" not in str(exc) and "4242" not in str(exc), exc
            else:
                raise AssertionError("a failed send looked successful")
    finally:
        telegram.requests.post = real


def test_an_unset_actions_secret_does_not_blank_the_sender():
    """Actions passes a missing secret as "", which Resend refuses as a From."""
    sent = []

    class Reply:
        status_code, text = 200, ""

    real = email_mod.requests.post
    email_mod.requests.post = lambda url, headers, json, timeout: sent.append(json) or Reply()
    try:
        with_env({**ALL, "ALERT_EMAIL_FROM": ""}, lambda: email_mod.send("s", "b", transport="resend"))
    finally:
        email_mod.requests.post = real
    assert sent[0]["from"] == "onboarding@resend.dev"


def test_public_logs_never_name_a_match():
    import contextlib
    import io
    from score.run import print_table
    row = {"fit_score": 8.0, "title": "Engineer 1", "company": "Acme", "reasoning": "3.4 years"}
    for public in ("true", None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with_env({"GITHUB_ACTIONS": public}, lambda: (
                print_table([row]), run_main([job(1)], env={**ALL, "GITHUB_ACTIONS": public})))
        assert ("Engineer 1" in out.getvalue()) is (public is None)


# --- routing in notify.run.main -------------------------------------------------

def run_main(jobs, *, env=None, sent_today=0, cap=40, ntfy_fails=False, email_fails=False):
    records, digests, pushes, mails = [], [], [], []
    patches = {
        "pending_jobs": lambda *a, **k: list(jobs),
        "record": lambda job_id, channel, ok, err: records.append((job_id, channel, ok)),
        "prune_failures": lambda days: 0,
        "pings_sent_today": lambda channels: sent_today,
    }
    saved = {k: getattr(nr, k) for k in patches}
    real = (instant.send_ntfy, instant.send_email, nr.email_channel.send, nr.yaml.safe_load)
    real_argv = sys.argv

    def fake_ntfy(payload):
        if ntfy_fails:
            raise RuntimeError("ntfy 502: bad gateway")
        pushes.append(payload)

    def fake_email(js, dashboard=""):
        if email_fails:
            raise RuntimeError("resend 403")
        mails.append([j["job_id"] for j in js])
        return "resend"

    try:
        for k, v in patches.items():
            setattr(nr, k, v)
        instant.send_ntfy, instant.send_email = fake_ntfy, fake_email
        def fake_digest(subject, body, **kw):
            if email_mod.transport() is None:      # as the real send() behaves
                raise email_mod.NotConfigured("no email transport configured")
            digests.append(body)
            return "smtp"
        nr.email_channel.send = fake_digest
        nr.yaml.safe_load = lambda _: {"ping_threshold": 6.5, "max_pings_per_day": cap}
        sys.argv = ["notify.run"]
        with_env(env or ALL, nr.main)
    finally:
        for k, v in saved.items():
            setattr(nr, k, v)
        instant.send_ntfy, instant.send_email, nr.email_channel.send, nr.yaml.safe_load = real
        sys.argv = real_argv
    return records, digests, pushes, mails


def test_every_job_gets_a_push_and_the_run_gets_one_email():
    records, digests, pushes, mails = run_main([job(1, 9.0), job(2)])
    assert len(pushes) == 2 and mails == [[1, 2]] and not digests
    assert {(j, c) for j, c, ok in records if ok} == {
        (1, "ntfy"), (1, "email-instant"), (2, "ntfy"), (2, "email-instant")}


def test_one_channel_failing_still_counts_as_delivered():
    records, digests, pushes, mails = run_main([job(1)], ntfy_fails=True)
    assert mails == [[1]] and not digests
    assert (1, "ntfy", False) in records and (1, "email-instant", True) in records


def test_both_failing_falls_back_to_the_digest_in_the_same_run():
    records, digests, _, _ = run_main([job(1)], ntfy_fails=True, email_fails=True)
    assert len(digests) == 1 and "ntfy: ntfy 502" in digests[0] and "resend 403" in digests[0]
    assert (1, "email", True) in records


def test_jobs_over_the_daily_cap_go_to_the_digest_not_dropped():
    records, digests, pushes, _ = run_main([job(1, 9.5), job(2, 8.0), job(3, 7.0)],
                                           sent_today=39, cap=40)
    assert len(pushes) == 1 and pushes[0]["title"].startswith("[JOB 9.5]"), \
        "the best job must take the last slot"
    assert len(digests) == 1 and "daily ping cap (40) reached" in digests[0]
    assert {j for j, c, ok in records if c == "email" and ok} == {2, 3}


def test_with_nothing_configured_nothing_is_lost():
    # No ntfy and no email transport: nothing can be sent, and no success row
    # is written, so the next run retries every job.
    records, digests, pushes, mails = run_main([job(1)], env=NOTHING)
    assert not pushes and not mails
    assert not any(ok for _, _, ok in records)


def test_a_zero_cap_means_unlimited():
    _, digests, pushes, _ = run_main([job(i) for i in range(5)], sent_today=500, cap=0)
    assert len(pushes) == 5 and not digests


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"  pass  {name}")
            except AssertionError as exc:
                failed += 1
                print(f"  FAIL  {name}: {exc or 'assertion failed'}")
    print(f"\n{failed} failed" if failed else "\nall tests passed")
    sys.exit(1 if failed else 0)
