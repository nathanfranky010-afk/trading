"""Separable synthetic development and future archives; generating development never builds the holdout."""

import argparse
import json

from tests.fixtures.market.adaptive_portfolio import adaptive_fixture, policy
from tests.fixtures.market.quant_archive import FIRST, STRIDE


def partition(part, *, development_slots=140, holdout_slots=54, first_fold=30):
    if part == "policy":
        return policy()
    if part not in {"development", "holdout"}:
        raise ValueError("unknown archive part")
    slots = development_slots if part == "development" else development_slots + holdout_slots
    data = adaptive_fixture(slots)
    data["dataset_revision"] = "synthetic-validation-v1"
    data["spec"].update(calibration_from=FIRST + first_fold * STRIDE, test_from=FIRST + development_slots * STRIDE)
    if part == "holdout":
        data["frames"] = data["frames"][development_slots:]
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=("development", "holdout", "policy"))
    print(json.dumps(partition(parser.parse_args().part), separators=(",", ":")))
