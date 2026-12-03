"""The dashboard (/dashboard): tiles, two ECharts and the top customers."""

from __future__ import annotations

from datetime import date

from nicegui import ui

from . import db, fmt
from .theme import Heading

STATUS_HEX = {'open': '#2563eb', 'pending': '#d97706', 'resolved': '#16a34a', 'closed': '#6b7280'}
AXIS = {'axisLabel': {'color': '#8a8f98'}, 'axisLine': {'lineStyle': {'color': '#8a8f9855'}},
        'splitLine': {'lineStyle': {'color': '#8a8f9826'}}}
RANGES = [7, 30, 90]


def dashboard_page(shell) -> None:
    ui.page_title('Dashboard · Helpdesk')
    Dashboard(shell)


def trend(current: int, previous: int) -> tuple[str, str] | None:
    """A "+12%" style badge (text, classes) comparing with the previous period."""
    if previous == 0:
        return None
    change = round(100 * (current - previous) / previous)
    sign = '+' if change > 0 else ('−' if change < 0 else '±')
    color = 'bg-green-100 text-green-800 dark:bg-green-400/15 dark:text-green-300' if change >= 0 else \
        'bg-red-100 text-red-800 dark:bg-red-400/15 dark:text-red-300'
    return f'{sign}{abs(change)}%', color


class Dashboard:

    def __init__(self, shell) -> None:
        self.shell = shell
        shell.page = self
        self.days = 30
        with ui.column().classes('w-full gap-4 p-3 sm:p-6 max-w-[1400px]') as self.root:
            Heading('Dashboard', 1).classes('text-xl font-semibold')
            self.tiles()
            with ui.grid().classes('w-full gap-4 grid-cols-1 lg:grid-cols-5'):
                with ui.card().props('flat bordered').classes('lg:col-span-2 gap-2'):
                    ui.label('Tickets by status').classes('text-base font-semibold')
                    self.status_chart = ui.echart(self._status_options()).classes('w-full h-72')
                with ui.card().props('flat bordered').classes('lg:col-span-3 gap-2'):
                    with ui.row().classes('w-full items-center gap-2'):
                        self.per_day_title = ui.label().classes('text-base font-semibold')
                        ui.space()
                        with ui.button_group().props('flat').classes('border border-neutral-300 '
                                                                      'dark:border-neutral-700 rounded-lg') \
                                .props('role=group aria-label="Range"'):
                            self.range_buttons = {
                                days: ui.button(f'{days} days', on_click=lambda d=days: self.set_range(d))
                                .props('flat no-caps dense').classes('px-3 text-sm') for days in RANGES}
                    self.per_day_chart = ui.echart(self._per_day_options()).classes('w-full h-72')
            with ui.card().props('flat bordered').classes('w-full gap-2'):
                ui.label('Top customers').classes('text-base font-semibold')
                ui.label('Most open or pending tickets').classes('text-xs text-grey-6 -mt-2')
                self.customers = ui.table(columns=[
                    {'name': 'name', 'label': 'Customer', 'field': 'name', 'align': 'left'},
                    {'name': 'company', 'label': 'Company', 'field': 'company', 'align': 'left'},
                    {'name': 'n', 'label': 'Open tickets', 'field': 'n', 'align': 'right'},
                ], rows=[], row_key='name').props('flat hide-bottom').classes('w-full')
        self._update_range_buttons()
        self.refresh_live(None)

    @ui.refreshable_method
    def tiles(self) -> None:
        n = db.dashboard_numbers()
        tiles = [
            ('Open tickets', n['open'], 'inbox', 'primary', 'Open and pending', None),
            ('Urgent open', n['urgent'], 'local_fire_department', 'urgent', 'Need attention first', None),
            ('Created today', n['created_today'], 'add_circle_outline', 'open', 'vs yesterday',
             trend(n['created_today'], n['created_yesterday'])),
            ('Resolved this week', n['resolved_week'], 'task_alt', 'resolved', 'vs the previous week',
             trend(n['resolved_week'], n['resolved_prev_week'])),
        ]
        with ui.grid().classes('w-full gap-4 grid-cols-1 sm:grid-cols-2 xl:grid-cols-4'):
            for title, value, icon, color, caption, badge in tiles:
                with ui.card().props('flat bordered').classes('gap-1 p-4'):
                    with ui.row().classes('items-center gap-2 no-wrap'):
                        ui.icon(icon, size='20px', color=color)
                        ui.label(title).classes('text-sm text-grey-8 dark:text-grey-4')
                    ui.label(f'{value:,}').classes('text-3xl font-semibold tabular-nums')
                    with ui.row().classes('items-center gap-2'):
                        if badge:
                            ui.label(badge[0]).classes(f'pill {badge[1]}')
                        ui.label(caption).classes('text-xs text-grey-6')

    def _status_options(self) -> dict:
        counts = db.by_status()
        return {
            'grid': {'left': 8, 'right': 8, 'top': 16, 'bottom': 8, 'containLabel': True},
            'tooltip': {'trigger': 'axis'},
            'xAxis': {'type': 'category', 'data': [fmt.STATUS_LABEL[s] for s in db.STATUSES], **AXIS,
                      'axisLabel': {**AXIS['axisLabel'], 'interval': 0}},
            'yAxis': {'type': 'value', **AXIS},
            'series': [{'type': 'bar', 'barWidth': '55%', 'name': 'Tickets',
                        'data': [{'value': counts[s], 'itemStyle': {'color': STATUS_HEX[s],
                                                                    'borderRadius': [6, 6, 0, 0]}}
                                 for s in db.STATUSES]}],
        }

    def _per_day_options(self) -> dict:
        points = db.created_per_day(self.days)
        labels = [f'{date.fromisoformat(d):%b} {date.fromisoformat(d).day}' for d, _ in points]
        return {
            'grid': {'left': 8, 'right': 16, 'top': 16, 'bottom': 8, 'containLabel': True},
            'tooltip': {'trigger': 'axis'},
            'xAxis': {'type': 'category', 'data': labels, 'boundaryGap': False, **AXIS},
            'yAxis': {'type': 'value', 'minInterval': 1, **AXIS},
            'series': [{'type': 'line', 'name': 'Created', 'smooth': True, 'showSymbol': self.days <= 30,
                        'data': [n for _, n in points], 'itemStyle': {'color': '#4f46e5'},
                        'areaStyle': {'color': {'type': 'linear', 'x': 0, 'y': 0, 'x2': 0, 'y2': 1,
                                                'colorStops': [{'offset': 0, 'color': '#4f46e555'},
                                                               {'offset': 1, 'color': '#4f46e505'}]}}}],
        }

    def set_range(self, days: int) -> None:
        self.days = days
        self._update_range_buttons()
        self.per_day_chart.options.clear()
        self.per_day_chart.options.update(self._per_day_options())
        self.per_day_chart.update()

    def _update_range_buttons(self) -> None:
        self.per_day_title.set_text(f'Tickets created per day (last {self.days} days)')
        for days, button in self.range_buttons.items():
            pressed = days == self.days
            button.props(remove='flat unelevated color')
            button.props(f'{"unelevated color=primary" if pressed else "flat"} '
                         f'aria-pressed={"true" if pressed else "false"}')

    def refresh_live(self, ids: list[int] | None) -> None:
        self.tiles.refresh()
        self.status_chart.options.update(self._status_options())
        self.status_chart.update()
        self.per_day_chart.options.update(self._per_day_options())
        self.per_day_chart.update()
        self.customers.rows = [dict(r) for r in db.top_customers()]
