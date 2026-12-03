Repository: <this repository> (your working directory). Read BUILD-BRIEF.md first and follow it exactly; then SPEC.md. You run unattended overnight: nobody will answer questions, so make reasonable decisions, document them, and keep going until the work is done. When finished, also write your final report to apps/fasthtml/REPORT.md.

Your implementation: folder apps/fasthtml, framework **FastHTML (python-fasthtml 0.14.14)**, port **8604**.

Use FastHTML idioms (fast_app, FT components, routes returning partials, HTMX attributes, the bundled HTMX/SSE/WebSocket support, sessions via its signed cookie, MonsterUI or plain CSS/Pico as typical FastHTML developers do: pick one, pin it, vendor its assets, no CDN). Keep JavaScript to what FastHTML developers actually write. Document deviations honestly.

