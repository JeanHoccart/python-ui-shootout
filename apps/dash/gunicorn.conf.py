"""gunicorn settings for ./run.sh."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8605')}"
# Threads serve Dash callbacks concurrently; the CSV export runs in its own
# process (background callback), so a slow export never blocks anyone.
worker_class = "gthread"
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
threads = 8
timeout = 120
accesslog = os.environ.get("HELPDESK_ACCESS_LOG")
errorlog = "-"
loglevel = "warning"


def post_worker_init(worker):
    """Serve the index page once inside each worker.

    Dash registers the component bundles (Mantine, AG Grid, ...) the first time
    a process renders the index. Without this, a fresh worker answers 500 to
    bundle requests until it has served a page itself.
    """
    from helpdesk.app import server

    server.test_client().get("/login")
