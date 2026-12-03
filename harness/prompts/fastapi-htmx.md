Repository: <this repository> (your working directory). Read BUILD-BRIEF.md first and follow it exactly; then SPEC.md. You run unattended overnight: nobody will answer questions, so make reasonable decisions, document them, and keep going until the work is done. When finished, also write your final report to apps/fastapi-htmx/REPORT.md.

Your implementation: folder apps/fastapi-htmx, the "no Python UI framework" HTML reference: **FastAPI 0.159.0 + uvicorn 0.54.0 + Jinja2 3.1.6 + htmx 2.0.11** (vendored), port **8606**.

Build it as a typical team would without a Python UI framework: server-rendered Jinja templates and partials, htmx for interactions, the htmx SSE extension (vendored) for live updates, a small amount of hand-written JS where htmx cannot help (and maybe Alpine.js or SortableJS, vendored and pinned), a CSS approach of your choice (vendored, no CDN). Signed HttpOnly cookie sessions. Count and report the hand-written JS and CSS lines in the README.

