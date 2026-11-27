"""Check that the places a trip was planned between are the places the rider meant."""

import json

from openai import OpenAIError

from backend.assistant.generate import MODEL
from backend.assistant.llm import SHORT_TIMEOUT, llm
from prompts.loader import load_prompt

CHECK_PROMPT = load_prompt("place_check.md")


def is_meant(question: str, matches: list[tuple[str, str]]) -> bool:
    """Asks whether each place the search found is the place the rider meant.

    Args:
        question: The rider's question.
        matches: Each place as typed, with the place the search found for it.

    Returns:
        Whether every match is right, or True when the check can't be made, since the
        trip card names each place it found.
    """
    # Shape the matches the way place_check.md expects
    inputs = {
        "question": question,
        "matches": [
            {"typed": typed_place, "found": found_place} for typed_place, found_place in matches
        ],
    }

    # Ask the model for a one-word yes or no
    client = llm()
    try:
        response = client.with_options(timeout=SHORT_TIMEOUT).chat.completions.create(
            model=MODEL,
            temperature=0,
            max_tokens=1,
            messages=[
                {"role": "system", "content": CHECK_PROMPT},
                {"role": "user", "content": json.dumps(inputs)},
            ],
        )
    except OpenAIError as error:
        print(f"check: places left unchecked, {error}")
        return True

    # Anything but a "no" lets the trip through
    reply = (response.choices[0].message.content or "").strip().lower()
    return not reply.startswith("no")
