"""The New ticket dialog (SPEC section 7)."""

from __future__ import annotations

import reflex as rx

from . import ui
from .state import MAX_UPLOAD, CustomerOption, NewTicketState as S

UPLOAD_ID = "new-ticket"


def customer_option(c: CustomerOption, index) -> rx.Component:
    active = index == S.active_option
    return rx.box(
        rx.text(c.name, size="2", weight="medium"),
        rx.text(c.company, size="1", color_scheme="gray", aria_hidden="true"),
        role="option",
        aria_label=c.name,
        aria_selected=rx.cond(active, "true", "false"),
        on_mouse_down=rx.prevent_default,
        on_click=S.choose_customer(c.id),
        display="flex", justify_content="space-between", align_items="baseline", gap="12px",
        padding="6px 10px", border_radius="var(--radius-2)", cursor="pointer",
        background=rx.cond(active, rx.color("accent", 4), "transparent"),
        _hover={"background": rx.color("accent", 3)},
    )


def customer_combobox() -> rx.Component:
    return rx.box(
        # No debounce: each keystroke narrows the list at once, and a debounced
        # keystroke can never land after the click that picks an option.
        rx.debounce_input(rx.input(
            rx.input.slot(rx.icon("building-2", size=15)),
            id="new-customer",
            value=S.customer_query,
            on_change=S.set_customer_query,
            on_focus=S.show_customer_options,
            on_blur=S.hide_customer_options,
            on_key_down=S.customer_key,
            placeholder="Type to search 50 customers…",
            role="combobox",
            aria_autocomplete="list",
            aria_expanded=rx.cond(S.show_options, "true", "false"),
            aria_controls="customer-options",
            auto_complete=False,
        ), debounce_timeout=0),
        rx.cond(
            S.show_options,
            rx.box(
                rx.cond(
                    S.matches.length() > 0,
                    rx.foreach(S.matches, customer_option),
                    rx.text("No customer matches", size="2", color_scheme="gray", padding="8px"),
                ),
                id="customer-options",
                role="listbox",
                aria_label="Customers",
                position="absolute", top="calc(100% + 4px)", left="0", right="0", z_index="10",
                max_height="220px", overflow_y="auto", padding="4px",
                background=rx.color("gray", 1), border=f"1px solid {rx.color('gray', 6)}",
                border_radius="var(--radius-3)", box_shadow="var(--shadow-4)",
            ),
        ),
        position="relative",
    )


def attachments_zone() -> rx.Component:
    return rx.vstack(
        rx.text("Attachments", size="2", weight="medium"),
        rx.upload(
            rx.vstack(
                rx.icon("cloud-upload", size=22, color=rx.color("gray", 10)),
                rx.text("Drop files here or ", rx.text.strong("browse", color=rx.color("accent", 11)),
                        size="2"),
                rx.text("Several files allowed, up to 5 MB each", size="1", color_scheme="gray"),
                align="center", spacing="1",
            ),
            id=UPLOAD_ID,
            multiple=True,
            max_size=MAX_UPLOAD,
            # Only the count goes to the server: the rejected File objects would be
            # sent as binary websocket attachments.
            on_drop_rejected=lambda rejected: S.files_rejected(rejected.length()),
            padding="14px", width="100%", cursor="pointer",
            border=f"1px dashed {rx.color('gray', 7)}", border_radius="var(--radius-3)",
            background=rx.color("gray", 2),
            drag_active_style={"border_color": rx.color("accent", 9),
                               "background": rx.color("accent", 2)},
        ),
        rx.foreach(
            rx.selected_files(UPLOAD_ID),
            lambda name: rx.hstack(rx.icon("paperclip", size=14), rx.text(name, size="2"),
                                   align="center", spacing="2"),
        ),
        rx.cond(
            S.file_error != "",
            rx.callout.root(
                rx.callout.icon(rx.icon("triangle-alert")),
                rx.callout.text(S.file_error),
                rx.icon_button(rx.icon("x", size=14), size="1", variant="ghost", color_scheme="red",
                               aria_label="Dismiss", on_click=S.clear_file_error,
                               margin_left="auto"),
                color_scheme="red", size="1", width="100%", role="alert",
                display="flex", align_items="center",
            ),
        ),
        spacing="2", width="100%",
    )


def new_ticket_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("New ticket"),
            rx.dialog.description("Log a request on behalf of a customer.", size="2",
                                  color_scheme="gray", margin_bottom="16px"),
            rx.vstack(
                rx.vstack(
                    ui.field_label("Subject", "new-subject", ui.counter(S.subject_counter)),
                    rx.input(id="new-subject", value=S.subject, on_change=S.set_subject,
                             placeholder="Short summary of the problem", width="100%",
                             auto_focus=True),
                    ui.field_error(S.subject_error),
                    spacing="1", width="100%",
                ),
                rx.vstack(
                    ui.field_label("Description", "new-description"),
                    rx.text_area(id="new-description", value=S.description,
                                 on_change=S.set_description, rows="3", width="100%",
                                 placeholder="What happened? What has been tried?"),
                    spacing="1", width="100%",
                ),
                rx.grid(
                    rx.vstack(
                        ui.field_label("Customer", "new-customer"),
                        rx.box(customer_combobox(), width="100%"),
                        ui.field_error(S.customer_error),
                        spacing="1", width="100%",
                    ),
                    rx.vstack(
                        ui.field_label("Contact email", "new-email"),
                        rx.input(id="new-email", value=S.contact_email,
                                 on_change=S.set_contact_email, type="email",
                                 placeholder="name@company.example", width="100%"),
                        ui.field_error(S.email_error),
                        spacing="1", width="100%",
                    ),
                    columns=rx.breakpoints(initial="1", sm="2"), spacing="3", width="100%",
                ),
                rx.vstack(
                    rx.text("Priority", size="2", weight="medium"),
                    rx.select.root(
                        rx.select.trigger(aria_label="Priority", width="160px"),
                        rx.select.content(
                            *[rx.select.item(label, value=value) for value, label in ui.PRIORITY_LABELS],
                        ),
                        value=S.priority, on_change=S.set_priority,
                    ),
                    spacing="1",
                ),
                attachments_zone(),
                spacing="4", width="100%",
            ),
            rx.hstack(
                rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                rx.button("Create ticket", loading=S.creating,
                          on_click=[S.start_creating,
                                    S.create(rx.upload_files(upload_id=UPLOAD_ID))]),
                justify="end", spacing="3", margin_top="20px",
            ),
            max_width="560px",
        ),
        open=S.open,
        on_open_change=S.set_open,
    )
