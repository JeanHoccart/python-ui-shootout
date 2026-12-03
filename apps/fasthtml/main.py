"""Helpdesk, the FastHTML implementation. Run with ./run.sh (uvicorn, production mode)."""

import os

from fasthtml.common import *

from helpdesk import board, dashboard, db, export, newticket, panel, tickets
from helpdesk.live import hub
from helpdesk.ui import Icon

HERE = os.path.dirname(os.path.abspath(__file__))


def before(req, sess):
    """Beforeware: every page except the sign-in page needs a signed-in user."""
    user = db.user(sess["uid"]) if sess.get("uid") else None
    if user is None:
        return Redirect("/login")
    req.scope["auth"] = user


hdrs = (
    Meta(charset="utf-8"),
    Meta(name="viewport", content="width=device-width, initial-scale=1"),
    Meta(name="color-scheme", content="light dark"),
    # Back/forward reloads the URL, which holds the whole screen (SPEC 5), instead of a stale DOM snapshot.
    Meta(name="htmx-config", content='{"historyCacheSize": 0, "refreshOnHistoryMiss": true}'),
    Script("try { const t = localStorage.getItem('theme'); if (t) document.documentElement.dataset.theme = t }"
           " catch (e) {}"),
    Link(rel="icon", href="/favicon.svg", type="image/svg+xml"),
    Link(rel="stylesheet", href="/vendor/pico-2.1.1.indigo.min.css"),
    Link(rel="stylesheet", href="/app.css"),
    Script(src="/vendor/htmx-2.0.7.min.js"),
    Script(src="/vendor/fasthtml-js-1.0.12.js"),
    Script(src="/vendor/htmx-ext-sse-2.2.3.js"),
    Script(src="/vendor/sortable-1.15.6.min.js", defer=True),
    Script(src="/app.js", defer=True),
)

app, rt = fast_app(
    default_hdrs=False, hdrs=hdrs, static_path=os.path.join(HERE, "static"), title="Helpdesk",
    before=Beforeware(before, skip=["/login", r"/vendor/.*", r"/[\w-]+\.(css|js|svg)"]),
    secret_key=os.environ.get("HELPDESK_SECRET"), key_fname=os.path.join(HERE, ".sesskey"),
    session_cookie="helpdesk_session", canonical=False, htmlkw={"lang": "en"},
    on_startup=[hub.start])

for module in (tickets, panel, newticket, board, dashboard, export):
    module.ar.to_app(app)


def LoginPage(error: str = "", username: str = ""):
    return (Title("Sign in · Helpdesk"),
            Main(Article(
                Hgroup(Div(Icon("life-buoy"), cls="login-logo"), H1("Helpdesk"),
                       P("Sign in to your support workspace")),
                Form(Label("Username", Input(name="username", value=username, autocomplete="username",
                                             required=True, autofocus=not username)),
                     Label("Password", Input(name="password", type="password", autocomplete="current-password",
                                             required=True, autofocus=bool(username))),
                     P(Icon("circle-dashed"), error, role="alert", cls="login-error") if error else None,
                     Button("Sign in", type="submit"),
                     method="post", action="/login"),
                Small("Demo accounts: admin, agent, carol, dave (password = username).", cls="muted"),
                cls="login-card"),
                cls="login"))


@rt("/login")
def get(sess):
    if sess.get("uid"):
        return Redirect("/tickets")
    return LoginPage()


@rt("/login")
def post(sess, username: str = "", password: str = ""):
    user = db.check_login(username.strip(), password)
    if user is None:
        return LoginPage("Invalid username or password", username)
    sess["uid"] = user["id"]
    return Redirect("/tickets")


@rt("/logout")
def post(sess):
    sess.clear()
    return Redirect("/login")


@rt("/events")
async def get():
    """One Server-Sent Events stream per browser tab (htmx SSE extension)."""
    return EventStream(hub.stream())
