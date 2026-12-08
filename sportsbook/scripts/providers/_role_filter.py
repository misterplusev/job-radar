"""Shared hospitality/operations role filter for casino-hotel employers.

Several "sportsbooks" are really casino-hotel groups whose careers feed returns the whole
property: chefs, housekeepers, bartenders, spa staff, baggage handlers. Measured on the
live board 2026-08-10:

    Hard Rock Bet         1,527 rows, 82% operational  -> filtered since 2026-08-10
    Wynn Resorts            141 active, 38% hospitality -> unfiltered until now
    Bally's Corporation     105 active,  8%
    Caesars                  73 active,  1%
    DraftKings / PENN                    0%

This module holds the ONE copy of that logic. It was extracted verbatim from
providers/hardrock.py so behaviour there is unchanged (verified by replaying both against
all 1,527 Hard Rock titles in production). Any future term belongs here, not in a provider.

Semantics: a title is kept only if it (a) matches no exclude term AND (b) matches an
include pattern. Denylist-then-allowlist — deliberately conservative, because these feeds
are dominated by operational roles.
"""
from __future__ import annotations

import os
import re

# Roles clearly not sportsbook/corporate.
EXCLUDE_WORDS = [
    "attendant", "bell person", "bellman", "bellhop",
    "cook", "chef", "kitchen", "culinary", "steward", "butcher",
    "barista", "bartender", "bar attendant", "bar porter", "barback", "server", "wait", "host",
    "busser", "bus person", "expo",
    "cashier", "count team",
    "houseperson", "housekeeping", "housekeeper", "room attendant",
    "dealer", "table games",
    "slot", "evs ", "evs attendant", "floor attendant",
    "security", "surveillance", "guard",
    "front desk", "concierge", "valet", "bellstand", "baggage", "porter",
    "spa ", "salon", "massage", "manicur", "cosmetolog", "barber",
    "nightclub", "dayclub", "pool ", "recreation",
    "retail",
    "banquet", "catering",
    "warehouse", "inventory",
    "laundry", "grounds", "landscap",
    # food-service terms — without these, "manager"/"supervisor"/"coordinator" satisfied
    # the allowlist and 28 hospitality roles survived (verified on real Hard Rock titles).
    "cafe", "restaurant", "f&b", "food ", "beverage", "poker", "casino service",
    "lounge", "buffet", "steakhouse", "dining",
    # BUILDING-TRADES FIX 2026-08-10 (second pass). `facilities` is in the ALLOWLIST below —
    # correct for a corporate "Facilities Manager", wrong for a casino-hotel, where
    # "… - Facilities & Maintenance" is property upkeep. 20 such rows survived and two
    # reached Discord: "Appliance Technician - Facilities & Maintenance" and
    # "Maintenance Technician II - Facilities & Maintenance". Because the denylist runs
    # BEFORE the allowlist, naming the trades here fixes it without weakening `facilities`
    # for employers where it is legitimately a corporate function.
    "maintenance", "technician", "mechanic", "plumber", "carpenter", "painter",
    "locksmith", "upholster", "hvac", "custodian", "janitor", "groundskeeper",
    "appliance", "welder", "electrician", "plant mechanic", "plant engineer",
    # CASINO-FLOOR / HOTEL / F&B FIX 2026-08-10 (third pass). Found by reviewing what the
    # filter KEEPS rather than what it drops — the failure mode that reaches Discord is a
    # false KEEP, so the kept set is the set that must be read.
    #   cage / players club  -> casino cash-desk and loyalty-desk roles
    #   hotel / rooms / showroom -> property operations, not the sportsbook
    #   noodle / front of house / back of house -> F&B not caught by existing food terms
    #   receiving -> property goods-in ("Purchasing/Receiving - HRC Hollywood"), which the
    #                allowlist's `purchasing` term was letting through
    # NOT excluded on purpose: "player development". At ESPN BET/PENN that is a genuine
    # sportsbook VIP function, so blanket-dropping it would lose real roles.
    "cage", "players club", "hotel", "rooms controller", "showroom",
    "noodle", "front of house", "back of house", "receiving",
]

# Corporate / office / technology roles worth keeping.
INCLUDE_PATTERNS = re.compile(
    r"(?i)"
    r"(sportsbook|betting|gaming)"
    r"|(analyst|engineer|developer|architect|scientist)"
    r"|(manager|director|vp\b|vice\s*president|head\s+of|chief|officer|supervisor)"
    r"|(marketing|product|design|ux\b|creative)"
    # 'accounting' never matched 'Accountant'/'Accounts Payable' — widened 2026-08-10
    r"|(financ|account|payroll|audit|tax|treasury|controller|bookkeep)"
    r"|(legal|compliance|risk|regulatory|internal\s*control)"
    r"|(human\s*resources|hr\b|talent|recruit|people\s+ops)"
    r"|(digital|technology|it\b|software|data|platform|infrastructure)"
    r"|(strategy|operations|business\s*(development|intelligence|affairs)|corporate)"
    r"|(sales|partner|account\s*(manager|executive)|client)"
    r"|(communications|public\s*relations|pr\b|brand)"
    r"|(project\s*manager|program\s*manager|scrum\s*master|product\s*owner)"
    r"|(administrative|executive\s*assistant|coordinator)"
    r"|(intern|trainee|apprentice)"
    r"|(quality\s*assurance|qa\b|test)"
    r"|(supply\s*chain|procurement|purchasing)"
    r"|(real\s*estate|facilities|construction)"
    r"|(sports|sponsorship|athlete)"
    r"|(research|insights|consumer)"
)


def filter_enabled(env_var: str, default: str = "1") -> bool:
    """Per-provider toggle. Set <env_var>=0 to ingest every role."""
    return os.environ.get(env_var, default).strip().lower() in ("1", "true", "yes")


def is_corporate_role(title: str, enabled: bool = True) -> bool:
    if not enabled:
        return True
    t = (title or "").strip().lower()
    for kw in EXCLUDE_WORDS:
        if kw in t:
            return False
    return bool(INCLUDE_PATTERNS.search(t))
