"""Small building blocks shared by every screen, plus three tiny custom components.

The custom components only declare DOM event triggers Reflex does not ship
with argument specs (drag and drop, scroll metrics) and one keyboard hook.
"""

from __future__ import annotations

import reflex as rx
from reflex_base.event import no_args_event_spec
from reflex_base.vars import ObjectVar, Var
from reflex_components_core.el.elements.sectioning import Section
from reflex_components_core.el.elements.typography import Div

from . import fmt
from .state import Person

STATUS_LABELS = [("open", "Open"), ("pending", "Pending"), ("resolved", "Resolved"),
                 ("closed", "Closed")]
PRIORITY_LABELS = [("urgent", "Urgent"), ("high", "High"), ("normal", "Normal"), ("low", "Low")]
STATUS_ICONS = {"open": "circle-dot", "pending": "circle-pause", "resolved": "circle-check",
                "closed": "circle-x"}
PRIORITY_ICONS = {"urgent": "flame", "high": "arrow-up", "normal": "minus", "low": "arrow-down"}


# ── custom components ──────────────────────────────────────────────────────


def _scroll_metrics(e: ObjectVar) -> tuple[Var[float], Var[float], Var[float]]:
    target = e.target.to(ObjectVar)
    return (target.scrollTop.to(float), target.scrollHeight.to(float),
            target.clientHeight.to(float))


class ScrollBox(Div):
    """A scrolling div whose scroll events report where the user is."""

    on_scroll: rx.EventHandler[_scroll_metrics]
    on_scroll_end: rx.EventHandler[_scroll_metrics]


class DragItem(Div):
    """A div that can be dragged (HTML drag and drop)."""

    on_drag_start: rx.EventHandler[no_args_event_spec]
    on_drag_end: rx.EventHandler[no_args_event_spec]


class DropZone(Section):
    """A section that accepts dropped items."""

    on_drag_over: rx.EventHandler[no_args_event_spec]
    on_drag_enter: rx.EventHandler[no_args_event_spec]
    on_drop: rx.EventHandler[no_args_event_spec]


class KeyboardShortcuts(rx.Fragment):
    """Ctrl+K / ⌘K focuses the search box; Escape closes the ticket panel.

    Purely client-side, so keystrokes never travel to the server.
    """

    def add_imports(self):
        return {"react": [rx.ImportVar(tag="useEffect")]}

    def add_hooks(self):
        return ["""
useEffect(() => {
  const onKey = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      document.getElementById("search")?.focus();
    } else if (e.key === "Escape" && !e.defaultPrevented) {
      if (document.querySelector("[role=dialog], [role=menu], [role=listbox], [data-radix-popper-content-wrapper]")) return;
      document.getElementById("close-panel")?.click();
    }
  };
  window.addEventListener("keydown", onKey);
  return () => window.removeEventListener("keydown", onKey);
}, []);"""]


# Ctrl+Enter (⌘+Enter) submits the form of a text area; plain Enter adds a line.
CTRL_ENTER_SUBMITS = Var(
    "((e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) "
    "{ e.preventDefault(); e.target.form?.requestSubmit(); } })")


# ── pills, avatars, times ──────────────────────────────────────────────────


def status_pill(status: Var | str, size: str = "1") -> rx.Component:
    return rx.match(
        status,
        *[(value, rx.badge(rx.icon(STATUS_ICONS[value], size=12), label,
                           color_scheme=fmt.STATUS_COLOR[value], variant="soft", radius="full",
                           size=size))
          for value, label in STATUS_LABELS],
        rx.badge(status, variant="soft", radius="full", size=size),
    )


def priority_pill(priority: Var | str, size: str = "1") -> rx.Component:
    return rx.match(
        priority,
        *[(value, rx.badge(rx.icon(PRIORITY_ICONS[value], size=12), label,
                           color_scheme=fmt.PRIORITY_COLOR[value],
                           variant="soft" if value in ("urgent", "high") else "surface",
                           radius="full", size=size))
          for value, label in PRIORITY_LABELS],
        rx.badge(priority, variant="soft", radius="full", size=size),
    )


def avatar(p: Person | Var, size: str = "1") -> rx.Component:
    return rx.avatar(fallback=p.initials, size=size, radius="full", color_scheme=p.color,
                     variant="soft", aria_hidden="true")


def assignee(p: Person | Var) -> rx.Component:
    return rx.cond(
        p.id != "",
        rx.hstack(avatar(p), rx.text(p.name, size="2", truncate=True), spacing="2",
                  align="center", min_width="0", wrap="nowrap"),
        rx.hstack(rx.icon("circle-dashed", size=16, color=rx.color("gray", 8)),
                  rx.text("Unassigned", size="2", color_scheme="gray"), spacing="2",
                  align="center"),
    )


def when(text: Var | str, exact: Var | str, size: str = "2") -> rx.Component:
    """A relative time; the exact UTC timestamp shows on hover."""
    return rx.text(text, title=exact, size=size, color_scheme="gray", white_space="nowrap")


def field_error(message: Var) -> rx.Component:
    return rx.cond(
        message != "",
        rx.text(rx.icon("circle-alert", size=14), message, size="1", color_scheme="red",
                display="flex", align_items="center", gap="4px", role="alert"),
    )


def field_label(text: str, html_for: str, *extra: rx.Component) -> rx.Component:
    return rx.hstack(
        rx.el.label(text, html_for=html_for, font_size="var(--font-size-2)", font_weight="500"),
        rx.spacer(),
        *extra,
        align="center", width="100%",
    )


def counter(text: Var) -> rx.Component:
    return rx.text(text, size="1", color_scheme="gray", aria_live="polite")
