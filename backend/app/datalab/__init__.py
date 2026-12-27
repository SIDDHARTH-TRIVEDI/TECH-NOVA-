"""SENTINEL DATA LAB: makes and imports practice data, and tests the platform with it.

It has no storage of its own. Every record is created through the same services that people use, belongs to a
numbered dataset, and carries that dataset's label. The whole module exists only in demo mode.
"""

SYNTHETIC, PUBLIC, LIVE_FEED = "SYNTHETIC", "PUBLIC_DATASET", "LIVE_FEED"
ORIGIN = {SYNTHETIC: "synthetic", PUBLIC: "public", LIVE_FEED: "feed"}
MARKER = "SYNTHETIC DATA - made by SENTINEL DATA LAB for a demonstration. No real event, person or organization."
