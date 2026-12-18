"""Frontborne character and item catalog, generated from Shared/Game/SfItems.inl and
Shared/Game/Rules.cpp forces(). Coin prices: max(20, SP price / 100), like catalog.py.

The data is split over three modules so each stays small: catalog_gear_a (forces and
the first third of the items), catalog_gear_b and catalog_gear_c. The public names
(FORCES, ITEMS, the lookup maps, STARTER_FORCES) are the same as before.
"""

from catalog_gear_a import FORCES, ITEMS_A
from catalog_gear_b import ITEMS_B
from catalog_gear_c import ITEMS_C

# The three parts overlap by a few items at the edges; keep one entry per item id, and
# skip the two trimmed duplicate-name entries (ids 21276, 21277) so the catalog keeps
# the same 920 items as before the split.
_seen_ids = set()
_SKIP_IDS = {21276, 21277}
ITEMS = []
for _item in ITEMS_A + ITEMS_B + ITEMS_C:
    if _item["id"] in _seen_ids or _item["id"] in _SKIP_IDS:
        continue
    _seen_ids.add(_item["id"])
    ITEMS.append(_item)

FORCE_BY_CODE = {f["code"]: f for f in FORCES}
FORCE_BY_ID = {f["id"]: f for f in FORCES}
ITEM_BY_CODE = {i["code"]: i for i in ITEMS}
ITEM_BY_ID = {i["id"]: i for i in ITEMS}
STARTER_FORCES = [0]
