"""Opt-in evaluation of a structured plan on a synthetic requirement only."""

import os

import httpx

from agent.planner import Plan, compile_case


def evaluate() -> None:
    model = os.environ["QA_EVAL_MODEL"]
    response = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
        json={
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": "Return JSON following "
                    + str(Plan.model_json_schema())
                    + ". Plan the local cart criterion. "
                    "Keep one notebook after reload in a fresh empty cart. "
                    "Verify product and quantity before and after reload.",
                }
            ],
            "response_format": {"type": "json_object"},
        },
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    plan = Plan.model_validate_json(data["choices"][0]["message"]["content"])
    print(model, compile_case(plan)[1], data.get("usage", {}))


if __name__ == "__main__":
    evaluate()
