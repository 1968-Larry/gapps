"""Sort order for controls and subcontrols."""
import re


def ref_sort_key(ref, name=None):
    """
    Natural order on the reference code, so that A.5.2 comes before A.5.10 and
    the controls of one chapter follow each other. The name breaks ties.
    """
    parts = re.split(r"(\d+)", (ref or "").strip())
    key = tuple((0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in parts if p)
    return key, (name or "").lower()
