"""Slot extraction — fill the named slots a shape's Cypher template needs.

Each shape in `shapes.CANONICAL_CYPHER` carries `$param` placeholders.
Your `extract_slots(question, shape)` returns a dict whose keys are the
parameter names the template expects, e.g.:

  ShapeId.Q1 → {"ingredient": "ginger"}
  ShapeId.Q5 → {"cuisine": "Sichuan", "ingredient": "ginger"}
  ShapeId.Q9 → {"cuisine": "Italian"}
  ShapeId.Q10 → {"max_minutes": 30}
  ShapeId.Q14 → {"ingredient": "ginger", "exclude_ingredient": "garlic"}

See `data/eval_questions.jsonl` for the gold (question_text, shape, slots)
triples used by the autograder.
"""

import re

import spacy

from .shapes import ShapeId

# ---------------------------------------------------------------------------
# Schema vocabulary — canonical names as stored in the KG.
# ---------------------------------------------------------------------------

CUISINE_NAMES = [
    "World", "Asian", "European", "Americas",
    "Chinese", "Japanese", "Indian", "Thai",
    "Sichuan", "Italian", "French", "Spanish",
    "Tuscan", "Sicilian", "Mexican", "NorthAmerican",
]

# Sorted longest-first so "szechuan peppercorn" matches before "peppercorn".
INGREDIENT_NAMES = sorted([
    "ginger", "garlic", "basil", "orange", "turkey", "sage",
    "salt", "pepper", "peppercorn", "szechuan peppercorn", "chili",
    "tomato", "onion", "scallion", "soy sauce", "rice",
    "rice noodles", "wheat noodles", "egg", "chicken", "beef",
    "pork", "tofu", "shrimp", "fish", "lemon", "lime",
    "cilantro", "parsley", "thyme", "rosemary", "oregano",
    "flour", "butter", "cheese", "cream", "milk",
    "olive oil", "sesame oil", "vinegar",
], key=len, reverse=True)

TECHNIQUE_NAMES = [
    "wok", "braise", "saute", "roast", "grill", "steam",
    "fry", "bake", "boil", "simmer", "smoke", "poach",
]

# Load spaCy model once at module level for PERSON NER.
try:
    _NLP = spacy.load("en_core_web_sm")
except OSError:
    _NLP = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_cuisine(text: str) -> str | None:
    """Return the first matching canonical cuisine name, case-insensitive."""
    lower = text.lower()
    for name in CUISINE_NAMES:
        if name.lower() in lower:
            return name
    return None


def _find_ingredient(text: str) -> str | None:
    """Return the first matching canonical ingredient name, case-insensitive.

    Searches longest-first to avoid partial matches (e.g., "peppercorn"
    inside "szechuan peppercorn").
    """
    lower = text.lower()
    for name in INGREDIENT_NAMES:
        if name.lower() in lower:
            return name
    return None


def _find_technique(text: str) -> str | None:
    """Return the first matching canonical technique name."""
    lower = text.lower()
    for name in TECHNIQUE_NAMES:
        if name.lower() in lower:
            return name
    return None


def _find_author(text: str) -> str | None:
    """Extract an author name using spaCy NER (PERSON entity).

    Falls back to regex pattern 'by author <FirstName LastName>' if
    spaCy is unavailable.
    """
    # Try spaCy first
    if _NLP is not None:
        doc = _NLP(text)
        for ent in doc.ents:
            if ent.label_ == "PERSON":
                return ent.text
    # Fallback regex for "by author <Name>" or "by <Name>"
    m = re.search(r'by\s+author\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)', text)
    if m:
        return m.group(1)
    m = re.search(r'by\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)', text)
    if m:
        return m.group(1)
    return None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def extract_slots(question: str, shape: ShapeId) -> dict:
    """Extract slot values for the given shape from the question text.

    Return a dict whose keys EXACTLY match the `$param` names in
    shapes.CANONICAL_CYPHER[shape]. Values are in canonical KG form.
    """
    lower = question.lower()

    if shape == ShapeId.Q1:
        # {ingredient}
        return {"ingredient": _find_ingredient(lower)}

    elif shape == ShapeId.Q2:
        # {author}
        return {"author": _find_author(question)}

    elif shape in (ShapeId.Q3, ShapeId.Q4):
        # {cuisine}
        return {"cuisine": _find_cuisine(lower)}

    elif shape in (ShapeId.Q5, ShapeId.Q6):
        # {cuisine, ingredient}
        return {
            "cuisine": _find_cuisine(lower),
            "ingredient": _find_ingredient(lower),
        }

    elif shape == ShapeId.Q7:
        # {technique}
        return {"technique": _find_technique(lower)}

    elif shape == ShapeId.Q8:
        # {author, ingredient}
        return {
            "author": _find_author(question),
            "ingredient": _find_ingredient(lower),
        }

    elif shape == ShapeId.Q9:
        # {cuisine}  (ranked by popularity)
        return {"cuisine": _find_cuisine(lower)}

    elif shape == ShapeId.Q10:
        # {max_minutes}
        m = re.search(r'under\s+(\d+)\s*minutes', lower)
        return {"max_minutes": int(m.group(1)) if m else None}

    elif shape == ShapeId.Q11:
        # {cuisine}  (ingredients used in <cuisine> recipes)
        return {"cuisine": _find_cuisine(lower)}

    elif shape == ShapeId.Q12:
        # {cuisine}  (authors of <cuisine> recipes)
        return {"cuisine": _find_cuisine(lower)}

    elif shape == ShapeId.Q13:
        # {ingredient}  (ingredient hierarchy)
        return {"ingredient": _find_ingredient(lower)}

    elif shape == ShapeId.Q14:
        # {ingredient, exclude_ingredient}  — split on "but not"
        parts = lower.split("but not")
        pos_ingredient = _find_ingredient(parts[0]) if len(parts) > 0 else None
        neg_ingredient = _find_ingredient(parts[1]) if len(parts) > 1 else None
        return {
            "ingredient": pos_ingredient,
            "exclude_ingredient": neg_ingredient,
        }

    elif shape == ShapeId.Q15:
        # {technique}  (optionally tagged with <technique>)
        return {"technique": _find_technique(lower)}

    return {}
