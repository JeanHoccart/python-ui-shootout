"""Helpdesk — NiceGUI implementation (see README.md)."""

import os
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import Response
from nicegui import app, ui

from helpdesk import db, live  # noqa: F401  (live registers the change watcher)
from helpdesk.auth import AuthMiddleware, login_page  # noqa: F401  (registers /login)
from helpdesk.shell import root
from helpdesk.theme import CSS_FILE

app.add_middleware(AuthMiddleware)
app.add_static_files('/static', Path(__file__).parent / 'static')
app.colors(primary='#4f46e5', open='#2563eb', pending='#d97706', resolved='#16a34a', closed='#6b7280',
           urgent='#dc2626', high='#ea580c')
ui.add_css(CSS_FILE, shared=True)


@app.get('/attachments/{attachment_id}')
def download_attachment(attachment_id: int) -> Response:
    row = db.attachment(attachment_id)
    if row is None:
        raise HTTPException(404, 'Attachment not found')
    disposition = f"attachment; filename*=UTF-8''{quote(row['filename'])}"
    return Response(row['data'], media_type=row['content_type'], headers={'Content-Disposition': disposition})


ui.run(
    root=root,
    host='0.0.0.0',
    port=int(os.environ.get('PORT', '8602')),
    title='Helpdesk',
    favicon=Path(__file__).parent / 'static' / 'favicon.svg',
    dark=None,
    language='en-US',
    storage_secret=os.environ.get('HELPDESK_SECRET', 'local-development-secret'),
    reload=False,
    show=False,
    reconnect_timeout=10,
)
