import re
from typing import List, Tuple


def norm(value: str) -> str:
    value = (value or "").replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def clean_ws(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def split_role_boiler(desc: str, role_anchor: str, tail_anchors: List[str]) -> Tuple[str, str]:
    normalized = norm(desc)
    lowered = normalized.lower()
    role_start = lowered.find(role_anchor.lower()) if role_anchor else -1
    role_start = role_start if role_start >= 0 else 0

    cut = -1
    for anchor in tail_anchors:
        anchor_index = lowered[role_start:].find(anchor.lower())
        if anchor_index >= 0:
            absolute_index = role_start + anchor_index
            cut = absolute_index if cut == -1 else min(cut, absolute_index)

    role = normalized[role_start:cut].strip() if cut > role_start else normalized[role_start:].strip()
    boiler = ""
    if cut > role_start:
        boiler = (normalized[:role_start].strip() + "\n" + normalized[cut:].strip()).strip()

    return norm(role), norm(boiler)

