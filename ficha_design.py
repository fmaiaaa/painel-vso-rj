from base64 import b64encode
from pathlib import Path

import streamlit as st


@st.cache_data
def background():
    return b64encode(Path(__file__).with_name("fundo.jpg").read_bytes()).decode("ascii")


def ficha_header():
    css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@600;700;800&display=swap');
    .stApp {background:linear-gradient(135deg,rgba(4,66,143,.82),rgba(30,58,95,.55) 38%,rgba(203,9,53,.22) 72%,rgba(15,23,42,.45)),url('data:image/jpeg;base64,BACKGROUND') center / cover fixed; color:#172b45;font-family:Inter,sans-serif}
    [data-testid="stHeader"] {background:transparent}
    .block-container {max-width:1340px;margin:3rem auto 2rem;padding:clamp(1rem,3vw,2.75rem);
      border:1px solid rgba(255,255,255,.8);border-radius:22px;background:rgba(250,252,255,.96);
      box-shadow:0 18px 60px rgba(15,23,42,.22);color-scheme:light}
    h1,h2,h3,[data-testid="stMetricValue"] {font-family:Montserrat,sans-serif!important;color:#04428f!important}
    [data-testid="stMetric"] {background:white;border:1px solid #d9e2ed;border-top:3px solid #cb0935;
      border-radius:14px;padding:1rem;box-shadow:0 4px 14px rgba(4,66,143,.08)}
    [data-testid="stMetricLabel"],[data-testid="stWidgetLabel"],[data-testid="stCaptionContainer"] {color:#344760}
    .stButton button {border:0;border-radius:10px;background:linear-gradient(#cb0935,#9e0828);color:white;font-weight:600}
    .stButton button:hover {background:#04428f;color:white}
    .ficha-rule {height:3px;background:linear-gradient(90deg,#04428f,#cb0935,#04428f);margin:0.5rem 0 1rem;border-radius:3px}
    </style>"""
    st.markdown(css.replace("BACKGROUND", background()), unsafe_allow_html=True)
    st.image(str(Path(__file__).with_name("direcional.png")), width=205)
    st.markdown('<div class="ficha-rule"></div>', unsafe_allow_html=True)
