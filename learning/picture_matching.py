"""Picture Matching activity definition (target-to-choice, 5 rounds)."""
import random

ITEMS = [
    {"id": "hippo", "label": "Hippo"},
    {"id": "lion", "label": "Lion"},
    {"id": "turtle", "label": "Turtle"},
    {"id": "apple", "label": "Apple"},
    {"id": "sun", "label": "Sun"},
    {"id": "boat", "label": "Boat"},
    {"id": "butterfly", "label": "Butterfly"},
    {"id": "flower", "label": "Flower"},
    {"id": "elephant", "label": "Elephant"},
    {"id": "frog", "label": "Frog"},
    {"id": "penguin", "label": "Penguin"},
    {"id": "whale", "label": "Whale"},
    {"id": "monkey", "label": "Monkey"},
    {"id": "panda", "label": "Panda"},
    {"id": "banana", "label": "Banana"},
    {"id": "strawberry", "label": "Strawberry"},
    {"id": "watermelon", "label": "Watermelon"},
    {"id": "car", "label": "Car"},
    {"id": "airplane", "label": "Airplane"},
    {"id": "train", "label": "Train"},
    {"id": "rocket", "label": "Rocket"},
    {"id": "rainbow", "label": "Rainbow"},
    {"id": "balloon", "label": "Balloon"},
    {"id": "umbrella", "label": "Umbrella"},
]


def build_rounds(count=5, difficulty="standard"):
    """Return `count` target-to-choice matching rounds with shuffled options."""
    if count < 1 or count > len(ITEMS):
        raise ValueError(f"Round count must be between 1 and {len(ITEMS)}.")

    distractor_count = 2 if difficulty == "easy" else 3
    targets = random.sample(ITEMS, count)
    rounds = []
    for index, target in enumerate(targets, start=1):
        distractors = random.sample(
            [item for item in ITEMS if item["id"] != target["id"]],
            distractor_count,
        )
        choices = [dict(target)] + [dict(item) for item in distractors]
        random.shuffle(choices)
        rounds.append({
            "round_number": index,
            "prompt": f"Find the matching {target['label']}",
            "target": dict(target),
            "choices": choices,
            "answer_id": target["id"],
        })
    return rounds


ACTIVITY = {
    "id": "picture_matching",
    "title": "Picture Matching",
    "category": "Visual Recognition",
    "description": "Find the picture that matches the target.",
    "instruction": "Look at the big picture, then tap the card that matches it.",
    "accent": "berry",
    "icon": "match",
    "round_count": 5,
    "build_rounds": build_rounds,
}
