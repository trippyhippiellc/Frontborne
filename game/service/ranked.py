"""Ranked ratings, rank tiers and simple Elo maths for the Frontborne service.

Pure functions only: the HTTP handlers in frontborne_service.py own storage and
matchmaking. Ratings start at 1000, use a fixed K factor of 32, and are hidden
MMR values; the visible rank name comes from the tier table below.
"""

START_RATING = 1000
K_FACTOR = 32
MIN_RATING = 100
BOT_RATING = 1000

# (tier name, lowest rating, next tier's lowest rating) -- Diamond has no cap.
TIERS = (
    ("Bronze", 0, 900),
    ("Silver", 900, 1200),
    ("Gold", 1200, 1500),
    ("Platinum", 1500, 1800),
    ("Diamond", 1800, None),
)

ROMAN = {1: "I", 2: "II", 3: "III"}


def tier_for(rating):
    """Return (tier, division, label) for a rating, e.g. (Silver, 2, 'Silver II')."""
    r = max(0, int(rating))
    for name, low, high in TIERS:
        if high is None or r < high:
            if name == "Bronze":
                # Bronze is wider: three 300-point divisions from 0 to 899.
                division = 3 if r < 300 else (2 if r < 600 else 1)
            elif name == "Diamond":
                # Diamond and above: three 200-point divisions, the last open ended.
                division = 3 if r < 2000 else (2 if r < 2200 else 1)
            else:
                # Silver/Gold/Platinum: three 100-point divisions inside the tier.
                division = 3 if r < low + 100 else (2 if r < low + 200 else 1)
            return name, division, "%s %s" % (name, ROMAN[division])
    return "Diamond", 1, "Diamond I"


def expected_score(rating, opponent):
    """Elo expected score for `rating` against `opponent` (0.0 to 1.0)."""
    return 1.0 / (1.0 + 10.0 ** ((float(opponent) - float(rating)) / 400.0))


def rating_delta(rating, opponent, score):
    """Integer rating change for a result: score 1.0 win, 0.5 draw, 0.0 loss."""
    raw = K_FACTOR * (float(score) - expected_score(rating, opponent))
    delta = int(round(raw))
    # Always show a point of movement for a win or a loss, even against a far weaker/stronger foe.
    if score > 0.5 and delta < 1:
        delta = 1
    elif score < 0.5 and delta > -1:
        delta = -1
    return delta


def default_record():
    return {
        "rating": START_RATING,
        "best": START_RATING,
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "matches": 0,
        "history": [],
    }


def normalise_record(record):
    """Fill missing fields and keep types sane, for old or hand-edited store files."""
    rec = record if isinstance(record, dict) else {}
    base = default_record()
    for key in ("rating", "best", "wins", "losses", "draws", "matches"):
        try:
            value = int(rec.get(key, base[key]))
        except (TypeError, ValueError):
            value = base[key]
        base[key] = max(0 if key != "rating" else MIN_RATING, value)
    base["best"] = max(base["best"], base["rating"])
    hist = rec.get("history")
    base["history"] = [h for h in hist if isinstance(h, dict)][-50:] if isinstance(hist, list) else []
    return base
