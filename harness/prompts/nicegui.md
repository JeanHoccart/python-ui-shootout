Repository: <this repository> (your working directory). Read BUILD-BRIEF.md first and follow it exactly; then SPEC.md. You run unattended overnight: nobody will answer questions, so make reasonable decisions, document them, and keep going until the work is done. When finished, also write your final report to apps/nicegui/REPORT.md.

A previous builder already started this implementation in apps/nicegui (code exists, possibly half-finished). Review the current state first, keep what is good, fix what is not, and continue until the suite passes and the screenshots look right.

Your implementation: folder apps/nicegui, framework **NiceGUI 3.18.0**, port **8602**.

Use NiceGUI idioms (ui.page routes with path parameters, app.storage.user/browser, ui.table or ui.aggrid, Quasar components and props, ui.dialog, ui.notify, ui.left_drawer, ui.echart, binding, ui.timer if needed, and its mechanisms for pushing changes to other clients). Production mode (no reload, show=False), storage secret from an environment variable with a local default. Document deviations honestly.

