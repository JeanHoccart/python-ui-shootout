Repository: <this repository> (your working directory). Read BUILD-BRIEF.md first and follow it exactly; then SPEC.md. You run unattended overnight: nobody will answer questions, so make reasonable decisions, document them, and keep going until the work is done. When finished, also write your final report to apps/streamlit/REPORT.md.

A previous builder already started this implementation in apps/streamlit (code exists, possibly half-finished). Review the current state first, keep what is good, fix what is not, and continue until the suite passes and the screenshots look right.

Your implementation: folder apps/streamlit, framework **Streamlit 1.66.1**, port **8601**.

Use current Streamlit idioms (st.navigation / st.Page with url_path, st.query_params, st.session_state, st.fragment with run_every for periodic refresh, st.dialog, st.toast, st.dataframe/st.data_editor column config, st.pills / st.segmented_control, st.multiselect, theming in .streamlit/config.toml with light and dark). Streamlit has real limits for this spec (updates while typing, push to other sessions, a panel beside a list, drag and drop, accessible names on some widgets): use the closest idiomatic solution, or a well-known community component if that is what Streamlit developers actually use (name and pin it), and document every deviation honestly. No injected-JS hacks.

