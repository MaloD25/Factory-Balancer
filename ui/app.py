"""Factory Balancer Streamlit entry point."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from src.domain.scenario_io import load_scenario
from ui.pages import home, configuration, optimization, simulation, compare, performances
from ui.workflow import activate

SCENARIOS = ROOT / "data" / "scenarios"
PAGES = {
    "Accueil": home, "Configuration": configuration, "Optimisation": optimization,
    "Simulation et vérification": simulation, "Comparaison": compare, "Performances": performances,
}

st.set_page_config(page_title="Factory Balancer", page_icon="⚙️", layout="wide")
st.markdown("""
<style>
[data-testid="stMainBlockContainer"] {max-width: 1440px; padding-top: 2rem; padding-bottom: 4rem;}
[data-testid="stSidebar"] {border-right: 1px solid #2b394b;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {color:#ffab68;}
[data-testid="stMetric"] {
  background:#1a2433; border: 1px solid #324258; border-radius: 12px; padding: 1rem 1.15rem;
}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 12px;}
[data-testid$="BaseButton-primary"] {color:#121925;}
[data-testid$="BaseButton-primary"] p {color:inherit;}
.st-key-catalog [data-testid="stVerticalBlockBorderWrapper"] {background:#151f2c;}
.st-key-hero {
  background: linear-gradient(115deg,#263953 0%,#1a2636 68%,#242532 100%);
  border:1px solid #415771; border-left:4px solid #ffab68;
  border-radius: 16px; padding: 1.5rem 1.8rem; margin-bottom: .75rem;
}
.st-key-hero h1 {font-size:clamp(2rem,4.4vw,3.8rem); padding-top:0; letter-spacing:-.04em;}
.st-key-hero p {color:#d1deef;}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def predefined_catalog():
    return {path.stem: load_scenario(path) for path in sorted(SCENARIOS.glob("*.json"))}


def run():
    catalog = predefined_catalog()
    if "scenario" not in st.session_state:
        activate(st.session_state, next(iter(catalog.values())))
    with st.sidebar:
        st.markdown("**Factory Balancer**")
        st.caption("Équilibrage de la production")
        page = st.radio("Navigation", list(PAGES), key="page", label_visibility="collapsed")
        st.divider()
        scenario = st.session_state.scenario
        st.caption("Scénario actif")
        st.write(scenario.name)
        count = len(scenario.recipes)
        st.caption(f"{count} {'recette' if count == 1 else 'recettes'} · budget de {scenario.machine_budget} machines")
    try:
        PAGES[page](catalog)
    except (ValueError, OSError, OverflowError) as error:
        st.error(str(error))


run()
