"""Intent classifier — map NL question to a canonical ShapeId.

This file is your responsibility. Read the 15 supported shapes in
`shapes.ShapeId` and `shapes.CANONICAL_CYPHER`, then implement
`detect_shape` so that each of the 15 canonical eval questions in
`data/eval_questions.jsonl` is classified to the gold shape, and
adversarial / off-template questions return None.

The deterministic mapper is the production-discipline arm of M9B; a
classifier that returns the wrong shape on a supported question is a
real bug, and a classifier that returns a confident answer on an
off-template question is the silent-failure mode the Reading warns
against. Prefer None over a false positive.
"""

import re

from .shapes import ShapeId

# ---------------------------------------------------------------------------
# Schema vocabulary — used to detect entity mentions in questions.
# These must match the canonical names stored in the KG exactly.
# ---------------------------------------------------------------------------

# 16 cuisine names from the fixture (case-insensitive matching, canonical form preserved).
CUISINE_NAMES = [
    "World", "Asian", "European", "Americas",
    "Chinese", "Japanese", "Indian", "Thai",
    "Sichuan", "Italian", "French", "Spanish",
    "Tuscan", "Sicilian", "Mexican", "NorthAmerican",
]

# Cuisines that are parents (non-leaf) in the taxonomy — questions naming
# these need [:SUBCLASS_OF*0..] traversal to capture descendants.
HIERARCHICAL_CUISINES = {
    "World", "Asian", "European", "Americas",
    "Chinese",
}

# 40 ingredient names from the fixture.
INGREDIENT_NAMES = [
    "ginger", "garlic", "basil", "orange", "turkey", "sage",
    "salt", "pepper", "peppercorn", "szechuan peppercorn", "chili",
    "tomato", "onion", "scallion", "soy sauce", "rice",
    "rice noodles", "wheat noodles", "egg", "chicken", "beef",
    "pork", "tofu", "shrimp", "fish", "lemon", "lime",
    "cilantro", "parsley", "thyme", "rosemary", "oregano",
    "flour", "butter", "cheese", "cream", "milk",
    "olive oil", "sesame oil", "vinegar",
]

# 12 technique names from the fixture.
TECHNIQUE_NAMES = [
    "wok", "braise", "saute", "roast", "grill", "steam",
    "fry", "bake", "boil", "simmer", "smoke", "poach",
]


def _has_cuisine(text: str) -> str | None:
    """Return the canonical cuisine name if the lowercased text contains one."""
    lower = text.lower()
    for name in CUISINE_NAMES:
        if name.lower() in lower:
            return name
    return None


def _has_ingredient_cue(text: str) -> str | None:
    """Return the canonical ingredient name if text has 'use <ing>' or 'with <ing>'.

    Only fires when there is an explicit cue word — bare ingredient names
    without 'use'/'with' are NOT matched (prevents silent false positives).
    """
    lower = text.lower()
    # Check for ingredient cue patterns
    for name in sorted(INGREDIENT_NAMES, key=len, reverse=True):
        nl = name.lower()
        # "use <ingredient>" or "uses <ingredient>"
        if re.search(r'\buse[s]?\s+' + re.escape(nl) + r'\b', lower):
            return name
        # "with <ingredient>" (but not "with prep time")
        if re.search(r'\bwith\s+' + re.escape(nl) + r'\b', lower):
            return name
    return None


def _has_technique_cue(text: str) -> str | None:
    """Return the canonical technique name if text mentions 'require <technique>'
    or 'tagged with <technique>'."""
    lower = text.lower()
    for name in TECHNIQUE_NAMES:
        nl = name.lower()
        if re.search(r'\brequire[s]?\s+' + re.escape(nl), lower):
            return name
        if re.search(r'\btagged\s+with\s+' + re.escape(nl), lower):
            return name
    return None


def detect_shape(question: str) -> ShapeId | None:
    """Classify the question into one of the 15 ShapeId values, or None.

    Rules are applied in priority order — more-specific shapes fire before
    less-specific ones so that ambiguous questions resolve correctly.
    Returns None when no rule fires.
    """
    lower = question.lower()

    # ---- q15: "optionally tagged with <technique>" ----
    if "optionally tagged" in lower:
        return ShapeId.Q15

    # ---- q14: negation "use <X> but not <Y>" ----
    if "but not" in lower and _has_ingredient_cue(lower):
        return ShapeId.Q14

    # ---- q13: ingredient hierarchy "or any subtype" / "or any kind" ----
    if "or any subtype" in lower or "or any kind" in lower:
        return ShapeId.Q13

    # ---- q10: "under <N> minutes" / "prep time under" ----
    if re.search(r'under\s+\d+\s*minutes', lower):
        return ShapeId.Q10

    # ---- q11: "ingredients used in" ----
    if "ingredients used in" in lower:
        return ShapeId.Q11

    # ---- q12: "authors of" ----
    if "authors of" in lower:
        return ShapeId.Q12

    # ---- q9: "ranked by popularity" / "most popular" ----
    if "ranked by popularity" in lower or "most popular" in lower:
        return ShapeId.Q9

    # ---- q8: author + ingredient conjunction "by author <X> that use <Y>" ----
    has_author_cue = "by author" in lower or "by " in lower
    has_ingredient = _has_ingredient_cue(lower)
    cuisine = _has_cuisine(lower)
    technique = _has_technique_cue(lower)

    # Check for author mention via "by author" or "by <Name>"
    if has_author_cue and has_ingredient:
        # Must confirm there IS an author-like pattern
        if "by author" in lower or re.search(r'\bby\s+[A-Z][a-z]+', question):
            return ShapeId.Q8

    # ---- q7: "require <technique>" ----
    if technique and "optionally" not in lower:
        return ShapeId.Q7

    # ---- q6: hierarchical cuisine + ingredient conjunction ----
    if cuisine and has_ingredient and cuisine in HIERARCHICAL_CUISINES:
        return ShapeId.Q6

    # ---- q5: direct cuisine + ingredient conjunction ----
    if cuisine and has_ingredient and cuisine not in HIERARCHICAL_CUISINES:
        return ShapeId.Q5

    # ---- q4: hierarchical cuisine (parent in taxonomy) ----
    if cuisine and cuisine in HIERARCHICAL_CUISINES:
        return ShapeId.Q4

    # ---- q3: direct cuisine match ----
    if cuisine and cuisine not in HIERARCHICAL_CUISINES:
        return ShapeId.Q3

    # ---- q2: author only "by author <name>" / "by <Name>" ----
    if "by author" in lower or re.search(r'\bby\s+[A-Z][a-z]+', question):
        return ShapeId.Q2

    # ---- q1: single ingredient "use <ingredient>" / "with <ingredient>" ----
    if has_ingredient:
        return ShapeId.Q1

    # No rule matched — off-template.
    return None
