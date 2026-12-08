"""See labelling progress, and mark squares as done.

Run:
  uv run python -m labeling.progress                       (show progress + next 5 to do)
  uv run python -m labeling.progress --done chembarambakkam_2024-03_r2_c2 [more ids...]
  uv run python -m labeling.progress --undo chembarambakkam_2024-03_r2_c2
"""

import argparse
import csv
from collections import Counter

from labeling.prepare_labels import LABELS_DIR

QUEUE = LABELS_DIR / "queue.csv"


def set_status(queue: list[dict], ids: list[str], status: str) -> list[str]:
    """Set status for the given patch ids; returns ids that were not found."""
    known = {q["patch_id"]: q for q in queue}
    for pid in ids:
        if pid in known:
            known[pid]["status"] = status
    return [pid for pid in ids if pid not in known]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--done", nargs="*", default=[], help="patch ids to mark done")
    parser.add_argument("--undo", nargs="*", default=[], help="patch ids to mark todo again")
    parser.add_argument("--scratch", action="store_true",
                        help="use the from-scratch test squares (labels/queue_scratch.csv)")
    args = parser.parse_args()
    queue_path = LABELS_DIR / "queue_scratch.csv" if args.scratch else QUEUE

    with open(queue_path) as f:
        queue = list(csv.DictReader(f))
    missing = set_status(queue, args.done, "done") + set_status(queue, args.undo, "todo")
    if args.done or args.undo:
        with open(queue_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=queue[0].keys())
            writer.writeheader()
            writer.writerows(queue)
    for pid in missing:
        print(f"Not in the queue: {pid}")

    # status: todo = needs checking by hand, done = checked by hand,
    # auto = uses the automatic labels as they are (training lakes).
    for split in ("train", "test"):
        counts = Counter(q["status"] for q in queue if q["split"] == split)
        print(f"{split}: {counts['done']} checked by hand, {counts['todo']} to do, "
              f"{counts['auto']} automatic")
    todo = [q for q in queue if q["status"] == "todo"][:5]
    if todo:
        print("Next:", *(f"  {q['order']:>3}  {q['patch_id']}" for q in todo), sep="\n")


if __name__ == "__main__":
    main()
