"""Independent Streamlit Cloud entry point for a fresh deployment.

The same tested application runs on every Streamlit rerun; no scientific
data, scoring, or UI logic is duplicated.
"""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().with_name("app.py")), run_name="__main__")
