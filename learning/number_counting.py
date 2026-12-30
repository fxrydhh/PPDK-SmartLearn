"""Number Counting activity definition (count 1-9 objects, 5 rounds)."""
import random

ITEMS = [
    ("crab", "crab", "crabs"),
    ("star", "star", "stars"),
    ("apple", "apple", "apples"),
    ("fish", "fish", "fish"),
    ("butterfly", "butterfly", "butterflies"),
]


def build_rounds(count=5):
    """Return `count` counting rounds with distinct targets in 1..9."""
    if count < 1 or count > 9:
        raise ValueError("Round count must be between 1 and 9.")

    targets = random.sample(range(1, 10), count)
    # Present counts from smaller to larger to ease young learners in.
    targets.sort()

    rounds = []
    for index, target_count in enumerate(targets, start=1):
        item_id, singular, plural = random.choice(ITEMS)
        pool = [n for n in range(1, 10) if n != target_count]
        distractors = random.sample(pool, 3)
        numbers = sorted([target_count] + distractors)
        choices = [{"id": str(n), "label": str(n), "value": n} for n in numbers]
        rounds.append({
            "round_number": index,
            "prompt": f"Count the {plural} and tap the number.",
            "item_id": item_id,
            "item_label": singular if target_count == 1 else plural,
            "target_count": target_count,
            "choices": choices,
            "answer_id": str(target_count),
        })
    return rounds


ACTIVITY = {
    "id": "number_counting",
    "title": "Number Counting",
    "category": "Numeracy",
    "description": "Count the objects and pick the right number.",
    "instruction": "Count every picture in the box, then tap the matching number.",
    "accent": "sky",
    "icon": "count",
    "round_count": 5,
    "build_rounds": build_rounds,
}
