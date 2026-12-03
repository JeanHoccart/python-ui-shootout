"""The ticket panel beside the list or the board (SPEC section 6)."""

from __future__ import annotations

import reflex as rx

from . import fmt, ui
from .state import AppState, Entry, FileLink, PanelState as S

NARROW = "@media (max-width: 767px)"


def pill_select(label: str, value, on_change, items: list[tuple[str, str]], color) -> rx.Component:
    """A labelled select styled as a coloured pill; a choice saves at once."""
    return rx.vstack(
        rx.text(label, size="1", color_scheme="gray", weight="medium"),
        rx.select.root(
            rx.select.trigger(aria_label=label, variant="soft", radius="full", color_scheme=color),
            rx.select.content(*[rx.select.item(text, value=v) for v, text in items]),
            value=value, on_change=on_change, size="2",
        ),
        spacing="1",
    )


def color_of(value, mapping: dict[str, str]):
    return rx.match(value, *mapping.items(), "gray")


def assignee_select() -> rx.Component:
    return rx.vstack(
        rx.text("Assignee", size="1", color_scheme="gray", weight="medium"),
        rx.select.root(
            rx.select.trigger(aria_label="Assignee", variant="soft", radius="full",
                              color_scheme="gray"),
            rx.select.content(
                rx.select.item("Unassigned", value="none"),
                rx.select.separator(),
                rx.foreach(AppState.users, lambda u: rx.select.item(u.name, value=u.id)),
            ),
            value=S.assignee, on_change=S.set_assignee, size="2",
        ),
        spacing="1",
    )


def entry(e: Entry) -> rx.Component:
    message = rx.hstack(
        rx.avatar(fallback=e.author.initials, size="2", radius="full",
                  color_scheme=e.author.color, variant="soft", aria_hidden="true"),
        rx.box(
            rx.hstack(
                rx.text(e.author.name, size="2", weight="bold"),
                rx.cond(e.kind == "description",
                        rx.badge("Customer", size="1", variant="surface", color_scheme="gray")),
                ui.when(e.when, e.when_exact, size="1"),
                align="center", spacing="2", wrap="wrap",
            ),
            rx.text(e.text, size="2", white_space="pre-wrap", margin_top="4px"),
            padding="10px 12px", border_radius="var(--radius-4)", flex="1", min_width="0",
            background=rx.cond(e.kind == "description", rx.color("gray", 3), rx.color("accent", 2)),
            border=f"1px solid {rx.color('gray', 4)}",
        ),
        align="start", spacing="3", width="100%",
    )
    event = rx.hstack(
        rx.center(rx.icon("history", size=12), width="32px", flex_shrink="0",
                  color=rx.color("gray", 9)),
        rx.text(e.text, size="1", color_scheme="gray"),
        ui.when(e.when, e.when_exact, size="1"),
        align="center", spacing="2", width="100%", padding="2px 0",
    )
    return rx.cond(e.kind == "event", event, message)


def attachment(f: FileLink) -> rx.Component:
    return rx.hstack(
        rx.icon("paperclip", size=14, color=rx.color("gray", 10)),
        # reload_document: a real browser request (React Router would route it client-side).
        rx.link(f.name, href="/files/" + f.id.to_string(), download=f.name,
                reload_document=True, size="2"),
        rx.text(f.size, size="1", color_scheme="gray"),
        align="center", spacing="2",
    )


def details() -> rx.Component:
    return rx.vstack(
        rx.form(
            rx.vstack(
                ui.field_label("Subject", "panel-subject", ui.counter(S.subject_counter)),
                rx.input(id="panel-subject", name="subject", value=S.subject_draft,
                         on_change=S.set_subject_draft, on_blur=S.save_subject, width="100%",
                         size="2"),
                ui.field_error(S.subject_error),
                spacing="1", width="100%",
            ),
            on_submit=S.save_subject,
            reset_on_submit=False,
            width="100%",
        ),
        rx.hstack(
            pill_select("Status", S.status, S.set_status, ui.STATUS_LABELS,
                        color_of(S.status, fmt.STATUS_COLOR)),
            pill_select("Priority", S.priority, S.set_priority, ui.PRIORITY_LABELS,
                        color_of(S.priority, fmt.PRIORITY_COLOR)),
            assignee_select(),
            spacing="4", wrap="wrap",
        ),
        rx.vstack(
            ui.field_label("Contact email", "panel-email"),
            rx.input(id="panel-email", value=S.email_draft, on_change=S.set_email_draft,
                     on_blur=S.save_email, type="email", width="100%", size="2"),
            ui.field_error(S.email_error),
            spacing="1", width="100%",
        ),
        rx.cond(
            S.files.length() > 0,
            rx.vstack(rx.text("Attachments", size="1", color_scheme="gray", weight="medium"),
                      rx.foreach(S.files, attachment), spacing="1"),
        ),
        spacing="4", width="100%",
    )


def conversation() -> rx.Component:
    return rx.vstack(
        rx.heading("Conversation", size="2", as_="h3"),
        rx.vstack(rx.foreach(S.timeline, entry), spacing="3", width="100%"),
        rx.form(
            rx.vstack(
                ui.field_label("Reply", "panel-reply", ui.counter(S.reply_counter)),
                rx.text_area(id="panel-reply", name="reply", value=S.reply, on_change=S.set_reply,
                             custom_attrs={"on_key_down": ui.CTRL_ENTER_SUBMITS},
                             placeholder="Write a reply…",
                             rows="3", max_length=2000, width="100%", resize="vertical"),
                rx.hstack(
                    rx.text("Ctrl+Enter to send", size="1", color_scheme="gray"),
                    rx.button(rx.icon("send", size=14), "Send", type="submit", size="2"),
                    justify="between", align="center", width="100%",
                ),
                spacing="2", width="100%",
            ),
            on_submit=S.send_reply,
            reset_on_submit=False,
            width="100%",
        ),
        spacing="3", width="100%",
    )


def found() -> rx.Component:
    return rx.fragment(
        rx.hstack(
            rx.vstack(
                rx.heading(S.heading, as_="h2", size="4", weight="bold"),
                rx.text(rx.icon("building-2", size=13), S.customer, " · ", S.company, " · opened ",
                        rx.text.span(S.created, title=S.created_exact),
                        size="1", color_scheme="gray", display="flex", align_items="center",
                        gap="4px", wrap="wrap"),
                spacing="1", min_width="0", flex="1",
            ),
            rx.box(
                rx.cond(S.saved, rx.hstack(rx.icon("check", size=14), rx.text("Saved", size="1"),
                                           align="center", spacing="1",
                                           color=rx.color("green", 11))),
                role="status", aria_live="polite", padding_top="8px", white_space="nowrap",
            ),
            close_button(),
            align="start", spacing="3", width="100%",
        ),
        details(),
        rx.separator(size="4"),
        conversation(),
        rx.cond(
            AppState.is_admin,
            rx.box(
                rx.button(rx.icon("trash-2", size=14), "Delete ticket", color_scheme="red",
                          variant="soft", on_click=S.delete),
                padding_top="8px",
            ),
        ),
    )


def close_button() -> rx.Component:
    return rx.icon_button(rx.icon("x", size=18), id="close-panel", variant="ghost",
                          color_scheme="gray", aria_label="Close panel", on_click=S.close)


def not_found() -> rx.Component:
    return rx.vstack(
        rx.hstack(rx.spacer(), close_button(), width="100%"),
        rx.center(
            rx.vstack(
                rx.icon("file-question", size=32, color=rx.color("gray", 9)),
                rx.heading("Ticket not found", size="4", as_="h2"),
                rx.text("It may have been deleted, or the link is wrong.", size="2",
                        color_scheme="gray"),
                align="center", spacing="2",
            ),
            padding_y="48px", width="100%",
        ),
        width="100%",
    )


def ticket_panel() -> rx.Component:
    return rx.cond(
        S.ticket_id != 0,
        rx.el.aside(
            rx.vstack(rx.cond(S.found, found(), not_found()), spacing="4", padding="20px",
                      width="100%"),
            aria_label="Ticket",
            width="min(480px, 42vw)", flex_shrink="0", height="100%", overflow_y="auto",
            border_left=f"1px solid {rx.color('gray', 5)}", background=rx.color("gray", 1),
            style={NARROW: {"position": "fixed", "inset": "56px 0 0 0", "width": "100%",
                            "z_index": "20", "border_left": "none"}},
        ),
    )
