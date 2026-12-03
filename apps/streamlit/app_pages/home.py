import streamlit as st

# "/" is redirected to /tickets by the server; this covers in-app navigation to it.
st.switch_page(st.session_state.pages["all"])
