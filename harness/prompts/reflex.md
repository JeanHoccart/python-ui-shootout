Repository: <this repository> (your working directory). Read BUILD-BRIEF.md first and follow it exactly; then SPEC.md. You run unattended overnight: nobody will answer questions, so make reasonable decisions, document them, and keep going until the work is done. When finished, also write your final report to apps/reflex/REPORT.md.

Your implementation: folder apps/reflex, framework **Reflex 0.10.0**, port **8603** (serve frontend and backend on that single port in production if Reflex allows it, e.g. a single-port option; otherwise use 8613 for the backend and document it).

Use Reflex idioms (rx.State with computed vars and event handlers, background tasks, rx.table / data table components, Radix-based components, rx.dialog, rx.toast, rx.recharts, routing with dynamic route args, cookie/local storage vars, rx.upload). Production build in build.sh (the Next.js export), run in prod mode. For multi-user live updates use what Reflex offers (shared state, background tasks, or polling) and document it. Report the built frontend size in the README. Document deviations honestly.

