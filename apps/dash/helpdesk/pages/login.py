import dash
import dash_mantine_components as dmc
from dash import Input, Output, State, callback, dcc, no_update
from flask_login import login_user

from helpdesk.auth import check_password, safe_next
from helpdesk.ui import icon

dash.register_page(__name__, path="/login", title="Sign in · Helpdesk")


def layout(next=None, **_):  # noqa: A002 (query parameter name)
    return dmc.Center(
        className="login-page",
        children=dmc.Paper(
            withBorder=True, shadow="md", radius="lg", p="xl", w=380, maw="calc(100vw - 32px)",
            children=[
                dcc.Location(id="login-redirect", refresh=True),
                dcc.Store(id="login-next", data=safe_next(next)),
                dmc.Stack(gap="md", children=[
                    dmc.Group([dmc.ThemeIcon(icon("lifebuoy", 22), size="xl", radius="md"),
                               dmc.Stack([dmc.Title("Helpdesk", order=2),
                                          dmc.Text("Sign in to your support workspace", size="sm", c="dimmed")],
                                         gap=0)], gap="sm"),
                    dmc.Alert("Invalid username or password", id="login-error", color="red", variant="light",
                              icon=icon("alert-triangle", 18), hide=True),
                    dmc.TextInput(id="login-username", label="Username", autoComplete="username", n_submit=0,
                                  leftSection=icon("user", 16)),
                    dmc.PasswordInput(id="login-password", label="Password", autoComplete="current-password",
                                      n_submit=0),
                    dmc.Button("Sign in", id="login-submit", fullWidth=True, mt="xs"),
                    dmc.Text("Demo accounts: admin, agent, carol, dave (password = username)", size="xs",
                             c="dimmed", ta="center"),
                ]),
            ],
        ),
    )


@callback(
    Output("login-redirect", "href"),
    Output("login-error", "hide"),
    Input("login-submit", "n_clicks"),
    Input("login-username", "n_submit"),
    Input("login-password", "n_submit"),
    State("login-username", "value"),
    State("login-password", "value"),
    State("login-next", "data"),
    prevent_initial_call=True,
)
def sign_in(_click, _s1, _s2, username, password, target):
    user = check_password(username, password)
    if not user:
        return no_update, False
    login_user(user, remember=True)
    return target, True
