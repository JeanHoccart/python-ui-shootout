Repository: <this repository> (your working directory). Read BUILD-BRIEF.md first and follow it exactly; then SPEC.md. You run unattended overnight: nobody will answer questions, so make reasonable decisions, document them, and keep going until the work is done. When finished, also write your final report to apps/dash/REPORT.md.

Your implementation: folder apps/dash, framework **Dash 4.4.1**, port **8605**.

Use Dash idioms (multi-page apps with dash.register_page and path variables, dcc.Location, pattern-matching callbacks, dcc.Store, dash_ag_grid for the table with infinite row model, Dash Mantine Components (pin a version) for the UI, Plotly charts, dcc.Interval or a WebSocket extension for live updates, Flask-Login or a signed session for auth). Serve with a production WSGI server (gunicorn) in run.sh. Document deviations honestly.

