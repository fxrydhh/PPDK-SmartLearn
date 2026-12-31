"""Number Counting activity definition (count 1-9 objects, 5 rounds)."""
import random

ITEMS = [
    ("crab", "crab", "crabs"),
    ("star", "star", "stars"),
    ("apple", "apple", "apples"),
    ("fish", "fish", "fish"),
    ("butterfly", "butterfly", "butterflies"),
]


def build_rounds(count=5, difficulty="standard"):
    """Return `count` counting rounds with distinct targets in 1..9."""
    if count < 1 or count > 9:
        raise ValueError("Round count must be between 1 and 9.")

    if difficulty == "easy":
        source_range = range(1, 6) if count <= 5 else range(1, 10)
        distractor_count = 2
    elif difficulty == "challenging":
        source_range = range(max(1, 10 - max(count, 6)), 10)
        distractor_count = 3
    else:
        source_range = range(1, 10)
        distractor_count = 3

    targets = random.sample(source_range, count)
    # Present counts from smaller to larger to ease young learners in.
    targets.sort()

    rounds = []
    for index, target_count in enumerate(targets, start=1):
        item_id, singular, plural = random.choice(ITEMS)
        pool = [n for n in range(1, 10) if n != target_count]
        if difficulty == "challenging":
            nearest = sorted(pool, key=lambda n: abs(n - target_count))[:5]
            distractors = random.sample(nearest, distractor_count)
        else:
            distractors = random.sample(pool, distractor_count)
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
