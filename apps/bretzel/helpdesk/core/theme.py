"""The helpdesk's identity: one hue, and two component adjustments."""

from __future__ import annotations

from bretzel.theme import Theme

THEME = Theme(
    semantic={"primary": "#4f46e5"},  # indigo: distinct from Open (blue) and Urgent (red)
    semantic_dark={"primary": "#818cf8"},
    components={
        # The shipped checkbox hides its <input> with ``sr-only`` and draws
        # a box over it, so a pointer (or a test driver) aiming at the
        # input lands on the box. Here the real input sits on top, invisible,
        # and receives the click itself; ``peer-*`` styling is unchanged.
        "checkbox": {"slots": {
            "input": "peer absolute inset-0 z-10 m-0 h-full w-full cursor-pointer "
                     "appearance-none opacity-0",
        }},
    },
)

#: Words the framework writes itself.
TEXTS: dict[str, str] = {
    "sidebar.toggle": "Menu",
}
