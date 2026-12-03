"""Theme (light / dark / system, remembered per browser) and a few shared widgets."""

from __future__ import annotations

from pathlib import Path

from nicegui import app, ui
from nicegui.elements.mixins.text_element import TextElement

from . import fmt

THEMES = {'light': ('Light', 'light_mode', False), 'dark': ('Dark', 'dark_mode', True),
          'auto': ('System', 'contrast', None)}
CSS_FILE = Path(__file__).parent.parent / 'static' / 'app.css'


class Heading(TextElement):
    """A real <h1>–<h3> element (screen readers and the test suite look for headings)."""

    def __init__(self, text: str = '', level: int = 2) -> None:
        super().__init__(tag=f'h{level}', text=text)
        self.classes('m-0')


def apply_theme() -> ui.dark_mode:
    """Dark mode follows the system until the user picks one; the choice lives in app.storage.user."""
    theme = app.storage.user.get('theme', 'auto')
    return ui.dark_mode(THEMES.get(theme, THEMES['auto'])[2])


def theme_button(dark: ui.dark_mode) -> None:
    def pick(key: str) -> None:
        app.storage.user['theme'] = key
        dark.set_value(THEMES[key][2])
        button.props(f'icon={THEMES[key][1]}')
        for k, item in items.items():
            item.props(f'aria-checked={"true" if k == key else "false"}')
            checks[k].set_visibility(k == key)

    current = app.storage.user.get('theme', 'auto')
    with ui.button(icon=THEMES[current][1], color=None).props('flat round aria-label="Theme" aria-haspopup=menu') \
            .classes('text-grey-7 dark:text-grey-4') as button:
        ui.tooltip('Theme')
        items, checks = {}, {}
        with ui.menu().props('auto-close role=menu'):
            for key, (label, icon, _) in THEMES.items():
                with ui.menu_item(on_click=lambda k=key: pick(k)) \
                        .props(f'role=menuitemradio aria-checked={"true" if key == current else "false"}') as item:
                    with ui.item_section().props('avatar'):
                        ui.icon(icon, size='20px')
                    with ui.item_section():
                        ui.label(label)
                    with ui.item_section().props('side'):
                        checks[key] = ui.icon('check', size='18px', color='primary')
                        checks[key].set_visibility(key == current)
                items[key] = item


def pill(kind: str, text: str, *, dot: bool = True) -> ui.element:
    """A soft coloured pill for a status or priority value."""
    with ui.element('span').classes(f'pill {fmt.PILL[kind]}') as span:
        if dot:
            ui.element('span').classes('pill-dot')
        ui.label(text).classes('inline')
    return span


def avatar(name: str | None, user_id: int | None, size: str = '28px', *,
           color: str | None = None, text_color: str = 'white') -> ui.avatar:
    """Initials in a coloured circle (decorative: the name is always written next to it)."""
    with ui.avatar(color=color or fmt.avatar_color(user_id), text_color=text_color, size=size,
                   font_size='11px').classes('font-semibold').props('aria-hidden=true') as element:
        ui.label(fmt.initials(name))
    return element
