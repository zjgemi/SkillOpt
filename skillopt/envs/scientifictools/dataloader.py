"""ScientificTools data loader.

Loads scientific tool problem datasets
"""
from __future__ import annotations

import glob
import json
import os
import random

from skillopt.datasets.base import SplitDataLoader


def _normalize_item(log_file: str, images: dict) -> dict:
    """Normalise one raw entry into the dict shape SkillOpt expects."""
    fields = log_file.split("/")
    subject, topic, num = fields[-5], fields[-3], fields[-2]
    with open(log_file, "r") as f:
        log = json.load(f)
    with open(os.path.join(os.path.dirname(log_file), "generator_output.json"), "r") as f:
        problem = json.load(f)
    return {
        "id": f"{subject}__{topic}__{num}",
        "question": problem["problem"],
        "task_type": "coding",
        "ground_truth": log["verify_status"][0]["ground_truth_answer"],
        "image": images[subject],
    }


class ScientificToolsDataLoader(SplitDataLoader):
    """Data loader for ScientificTools benchmark problems.

    Supports split_mode="split_dir" (pre-split train/val/test directories)
    """

    def load_split_items(self, split_path: str) -> list[dict]:
        """Load all items for one split directory."""
        with open(os.path.join(split_path, "images.json"), "r") as f:
            images = json.load(f)
        log_files = glob.glob(f"{split_path}/*/raw/*/*/log.json")
        items = [_normalize_item(log_file, images) for log_file in log_files]
        random.shuffle(items)
        return items

