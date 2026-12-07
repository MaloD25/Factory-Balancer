"""Factory Balancer Streamlit entry point."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from src.domain.scenario_io import load_scenario
from ui.pages import home, optimization, performances
from ui.workflow import activate

SCENARIOS = ROOT / "data" / "scenarios"
PAGES = {"Accueil": home, "Optimisation": optimization, "Performances": performances}

st.set_page_config(page_title="Factory Balancer", page_icon="⚙️", layout="wide")
st.markdown("""
<style>
[data-testid="stMainBlockContainer"] {max-width: 1260px; padding: 1.7rem 3rem 2rem;}
[data-testid="stSidebar"] {width: 220px !important; min-width: 220px !important; border-right: 1px solid #2b394b;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {color:#ffab68;}
h1 {font-size: 2rem !important; letter-spacing: -.025em;}
h2 {font-size: 1.35rem !important;}
h3 {font-size: 1.1rem !important;}
[data-testid="stMetric"] {
  background:#1a2433; border: 1px solid #324258; border-radius: 9px; padding: .65rem .85rem;
}
[data-testid="stMetricValue"] {font-size: 1.55rem;}
.st-key-hero {
  background: linear-gradient(115deg,#263953 0%,#1a2636 68%,#242532 100%);
  border:1px solid #415771; border-left:4px solid #ffab68; border-radius:10px; padding:.7rem 1rem;
}
button[data-testid*="primary"], button[data-testid*="primary"] p {color:#131b25 !important;}
@media (max-width: 700px) {
  [data-testid="stMainBlockContainer"] {padding-left: 1rem; padding-right: 1rem;}
}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def predefined_catalog():
    return {path.stem: load_scenario(path) for path in sorted(SCENARIOS.glob("*.json"))}


def run():
    catalog = predefined_catalog()
    if "scenario" not in st.session_state:
        key = next(iter(catalog))
        activate(st.session_state, catalog[key])
        st.session_state["source"] = key
    with st.sidebar:
        st.markdown("**Factory Balancer**")
        page = st.radio("Navigation", list(PAGES), key="page", label_visibility="collapsed")
    try:
        PAGES[page](catalog)
    except (ValueError, OSError, OverflowError) as error:
        st.error(str(error))


run()
