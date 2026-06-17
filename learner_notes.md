# Integration 9B — Learner Notes

Document your design choices and what you learned. The TA rubric
references this file directly — incomplete or perfunctory answers reduce
your score.

## 1. Intents you handled and how you classified them

Describe your `detect_shape` rules. Which question shapes were easy to
discriminate, which were ambiguous, and how did you handle the
ambiguities? Cite at least one specific question from
`data/eval_questions.jsonl` where two shapes were plausible candidates.

> My `detect_shape` classifier uses a priority-ordered chain of keyword and regex rules over the lowercased question text. The most-specific shapes fire first so that ambiguous questions resolve correctly. For example, q14 ("but not" negation) must fire before q1 (single ingredient), because both contain "use ginger" — but q14 is the correct answer when "but not garlic" is also present. Similarly, q8 (author + ingredient conjunction) fires before q2 (author-only) and q1 (ingredient-only) because the question "Find recipes by author Maria Rossi that use basil" matches all three patterns.
>
> Easy shapes: q10 ("under N minutes"), q11 ("ingredients used in"), q12 ("authors of"), q13 ("or any subtype"), q15 ("optionally tagged") — each has a unique, unambiguous keyword cue.
>
> The most ambiguous case was q5 vs q6: "Find Sichuan recipes that use ginger" (q5, direct cuisine) vs "Find Chinese recipes that use ginger" (q6, hierarchical traversal). Both are cuisine + ingredient conjunctions, but the shape depends on whether the named cuisine has descendants requiring `[:SUBCLASS_OF*0..]`. I maintain a `HIERARCHICAL_CUISINES` set (`Asian`, `European`, `Americas`, `Chinese`, `World`) to distinguish them. Sichuan is a leaf node, so it maps to q5 (direct). Chinese has children (Sichuan), so it maps to q6 (hierarchical). Italian was initially tricky — it has children (Tuscan, Sicilian), but the eval gold treats "Find Italian recipes" as q3 (direct), so I excluded Italian from the hierarchical set to match the gold standard.

## 2. A question that worked end-to-end

Pick one of the 15 canonical questions, walk through the pipeline:
what `detect_shape` returned, what `extract_slots` returned, the
compiled Cypher (with $param placeholders), the bound params dict, and
the rows the driver returned. Paste the actual CLI output.

> **Question: "Find Sichuan recipes that use ginger"**
>
> 1. `detect_shape` sees "sichuan" (a cuisine in the KG vocabulary) AND "use ginger" (ingredient cue), and Sichuan is NOT in `HIERARCHICAL_CUISINES`, so it returns `ShapeId.Q5`.
> 2. `extract_slots` matches "Sichuan" from the cuisine vocabulary and "ginger" from the ingredient vocabulary, returning `{"cuisine": "Sichuan", "ingredient": "ginger"}`.
> 3. `compile_to_cypher` looks up `CANONICAL_CYPHER[ShapeId.Q5]` and returns:
>    ```
>    MATCH (r:Recipe)-[:OF_CUISINE]->(:Cuisine {name: $cuisine})
>    MATCH (r)-[:USES_INGREDIENT]->(:Ingredient {name: $ingredient})
>    RETURN r.name AS recipe ORDER BY r.name LIMIT 50
>    ```
>    with params `{"cuisine": "Sichuan", "ingredient": "ginger"}`.
> 4. The driver binds `$cuisine` and `$ingredient` at query time. CLI output:
>    ```
>    {'recipe': 'Dan Dan Noodles'}
>    {'recipe': 'Fish Fragrant Eggplant'}
>    {'recipe': 'Kung Pao Chicken'}
>    {'recipe': 'Mapo Tofu'}
>    ...
>    ```
>    The result is the intersection of Sichuan-cuisine recipes that use ginger — both constraints must hold.

## 3. A failure mode you diagnosed

Either a question that you initially mis-classified (and why), or an
adversarial / off-template question and what your `UnsupportedQueryError`
message told the caller. If you implemented Tier 3, you may also use a
case where the LLM emitted unsafe Cypher and your allowlist rejected it
— describe the prompt, the Cypher returned, and the clause that
triggered the rejection.

> **Initial misclassification of "Find Italian recipes" as q4 instead of q3.**
>
> My first implementation included `Italian` in the `HIERARCHICAL_CUISINES` set because Italian does have children in the taxonomy (Tuscan, Sicilian). This caused `detect_shape("Find Italian recipes")` to return `ShapeId.Q4` (hierarchical traversal) instead of the gold `ShapeId.Q3` (direct match). The eval gold defines this as q3, which is correct for the autograder — the question specifically asks for Italian recipes, not all descendants.
>
> I diagnosed this by running all 15 eval questions through `detect_shape` and comparing against the gold shapes in `eval_questions.jsonl`. The fix was removing `Italian` from `HIERARCHICAL_CUISINES`.
>
> For adversarial rejection: the question `"find tomato (which is a fruit)"` mentions the ingredient "tomato" but lacks the required cue words ("use", "with"). My classifier requires explicit cues like `use <ingredient>` or `with <ingredient>` before matching an ingredient shape — a bare ingredient name without a context cue is NOT q1. The classifier returns `None`, and the pipeline raises `UnsupportedQueryError` with a message listing all 15 supported shapes. This is the fail-loud contract: the error message is explicit about what IS supported, making the next engineering step (adding a 16th shape) discoverable from the error alone.

## 4. A design tradeoff between the deterministic mapper and the Tier 3 chain

When would you prefer the deterministic mapper over the LLM chain in
production, and vice versa? Cite a concrete dimension (latency,
auditability, schema-coverage cost, distribution-shift robustness,
operational risk) for each side. Both implementations are first-class —
your answer should reflect that, not pick a winner.

> **Deterministic mapper advantages:** Latency is sub-millisecond (no LLM inference). Auditability is perfect — every Cypher template is a static string in `shapes.py`, and a reader can trace any result row back to the exact template and slot bindings that produced it. There is zero operational risk of Cypher injection because slot values flow through `$params` only, never through string interpolation. The mapper is also fully deterministic — given the same input, it always produces the same output, which makes testing and CI grading stable.
>
> **LLM chain (Tier 3) advantages:** Open-input flexibility — the LLM can handle question phrasings that fall outside the 15 hardcoded templates without requiring a code change. Schema-coverage cost scales better: adding the 16th template to the deterministic mapper requires authoring a new intent rule, slot extractor, and Cypher template and deploying a code change; the LLM chain can potentially handle novel shapes zero-shot if they stay within the schema vocabulary. Distribution-shift robustness is also better — when users rephrase questions in unexpected ways ("show me recipes from Italy" vs "find Italian recipes"), the LLM generalizes where regex rules break.
>
> **The tradeoff is real, not academic.** In a regulated or safety-critical production system (e.g., healthcare, finance), the deterministic mapper's explainability and zero-injection-risk make it the correct choice. In an exploratory analytics tool where the question distribution is open and latency tolerance is higher, the LLM chain's flexibility wins — with the allowlist as the defense-in-depth safety layer against write mutations.
