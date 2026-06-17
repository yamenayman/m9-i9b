"""GraphCypherQAChain-style helper for the live-LLM Tier 3 path.

Triple-stated Tier 3 scoring methodology (verbatim in
integration-task-spec.md, the published Integration Guide Tier 3
section, and this docstring):

- The 15 canonical eval questions in data/eval_questions.jsonl are scored by
  exact-result-set equivalence against the deterministic mapper's output on
  the same fixture graph (the deterministic mapper is the gold).
- A Tier 3 answer is correct iff the executed Cypher returns exactly the
  same set of result rows as the deterministic mapper for that question;
  row order matters only for the two ranked questions (#9, #12) where
  ORDER BY is in the canonical shape.
- A Tier 3 answer that raises UnsupportedCypherError (allowlist rejection)
  counts as incorrect for that question but is REPORTED SEPARATELY in the autograder summary so learners can distinguish "LLM emitted unsafe Cypher"
  from "LLM emitted safe-but-wrong Cypher".
- Aggregation: report per-question correctness plus an overall accuracy
  (correct / 15). No partial credit on rows.
"""

from __future__ import annotations

import json
from typing import Any

from .allowlist import UnsupportedCypherError, validate_query_shape
from .few_shots import EXAMPLE_PAIRS, SCHEMA_PREAMBLE


# Graceful import — langchain_neo4j is optional (not installed in CI).
# When unavailable, set the symbol to None and let callers decide whether
# to skip with a clear reason or use a fake.
try:
    from langchain_neo4j import GraphCypherQAChain  # type: ignore
    LANGCHAIN_AVAILABLE = True
except ImportError:
    GraphCypherQAChain = None  # type: ignore
    LANGCHAIN_AVAILABLE = False


def build_prompt(question: str) -> str:
    """Compose the LLM prompt: schema preamble + few-shots + question.

    Format:
      - Start with SCHEMA_PREAMBLE.
      - Append each EXAMPLE_PAIRS entry as "Q: ...\\nCypher: ...\\nParams: ...".
      - End with "Q: {question}\\nCypher:" so the LLM continues with Cypher.
    """
    parts = [SCHEMA_PREAMBLE, ""]

    for example in EXAMPLE_PAIRS:
        parts.append(f"Q: {example['q']}")
        parts.append(f"Cypher: {example['cypher']}")
        parts.append(f"Params: {json.dumps(example['params'])}")
        parts.append("")

    parts.append(f"Q: {question}")
    parts.append("Cypher:")

    return "\n".join(parts)


def _parse_llm_response(response: str) -> tuple[str, dict]:
    """Parse the LLM response to extract a Cypher string and a params dict.

    Expected format:
      Cypher: <cypher string>
      Params: {<json dict>}
    """
    cypher = ""
    params = {}

    for line in response.splitlines():
        line = line.strip()
        if line.startswith("Cypher:"):
            cypher = line[len("Cypher:"):].strip()
        elif line.startswith("Params:"):
            params_str = line[len("Params:"):].strip()
            if params_str:
                try:
                    params = json.loads(params_str)
                except json.JSONDecodeError:
                    params = {}

    return cypher, params


def run_chain(driver, llm_client, question: str) -> dict[str, Any]:
    """Run one question through the chain end-to-end.

    Returns a dict with keys:
      - "question": the input question
      - "cypher":   the LLM-emitted Cypher string (or None if the LLM
                    refused / returned empty)
      - "params":   the params dict the LLM emitted (or {} if none)
      - "rows":     list of result rows from session.run (or [] if
                    the allowlist rejected the Cypher)
      - "rejected": True iff the allowlist raised; False otherwise
      - "rejection_reason": the UnsupportedCypherError message, or None
    """
    # 1. Build the prompt
    prompt = build_prompt(question)

    # 2. Invoke the LLM
    response = llm_client.invoke(prompt)
    # Handle LangChain message objects (have .content) or plain strings
    if hasattr(response, "content"):
        response_text = response.content
    else:
        response_text = str(response)

    # 3. Parse the response
    cypher, params = _parse_llm_response(response_text)

    if not cypher:
        return {
            "question": question,
            "cypher": None,
            "params": {},
            "rows": [],
            "rejected": False,
            "rejection_reason": None,
        }

    # 4. Validate against the allowlist BEFORE executing
    try:
        validate_query_shape(cypher)
    except UnsupportedCypherError as e:
        return {
            "question": question,
            "cypher": cypher,
            "params": params,
            "rows": [],
            "rejected": True,
            "rejection_reason": str(e),
        }

    # 5. Execute the Cypher
    with driver.session() as session:
        result = session.run(cypher, **params)
        rows = [row.data() for row in result]

    return {
        "question": question,
        "cypher": cypher,
        "params": params,
        "rows": rows,
        "rejected": False,
        "rejection_reason": None,
    }
