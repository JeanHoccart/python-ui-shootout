import dash
import dash_mantine_components as dmc
from dash import dcc

from helpdesk.ui import icon

dash.register_page(__name__, path="/404", title="Not found · Helpdesk")


def layout(**_):
    return dmc.Center(dmc.Stack(align="center", gap="xs", children=[
        icon("inbox-off", 40),
        dmc.Title("Page not found", order=3),
        dmc.Text("This address does not exist in the helpdesk.", c="dimmed"),
        dcc.Link(dmc.Button("Back to tickets", variant="light"), href="/tickets/all"),
    ]), mih=400)
