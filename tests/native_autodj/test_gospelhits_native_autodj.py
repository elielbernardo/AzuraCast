from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parents[2] / "util" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from configure_gospelhits_native_autodj import (  # noqa: E402
    EXPECTED_GROUP_MEMBERS,
    ROTATION_WINDOWS,
    normalize_schedule,
    schedule_items,
    target_schedule,
)


class GospelHitsNativeAutoDjTests(unittest.TestCase):
    def test_existing_group_members_are_the_confirmed_sequence(self):
        self.assertEqual(
            EXPECTED_GROUP_MEMBERS,
            [169, 168, 172, 170, 168, 170, 168, 149],
        )

    def test_rotation_windows_exclude_special_programs_and_top_hits(self):
        self.assertEqual(
            ROTATION_WINDOWS,
            [
                {"days": [1, 2, 3, 4, 5], "start_time": 0, "end_time": 1200},
                {"days": [1, 2, 3, 4, 5], "start_time": 1800, "end_time": 2100},
                {"days": [6], "start_time": 0, "end_time": 1000},
                {"days": [6], "start_time": 1100, "end_time": 1200},
                {"days": [7], "start_time": 0, "end_time": 1200},
                {"days": [7], "start_time": 1300, "end_time": 0},
            ],
        )

    def test_group_schedule_resets_group_and_nested_member_queues(self):
        items = schedule_items(for_group=True)
        self.assertEqual(len(items), len(ROTATION_WINDOWS))
        self.assertTrue(all(item["reset_queue_at_start"] for item in items))
        self.assertTrue(all(item["reset_queue_recursive"] for item in items))

    def test_rotation_schedule_does_not_force_queue_reset(self):
        items = schedule_items(for_group=False)
        self.assertEqual(len(items), len(ROTATION_WINDOWS))
        self.assertTrue(all(not item["reset_queue_at_start"] for item in items))
        self.assertTrue(all(not item["reset_queue_recursive"] for item in items))

    def test_schedule_normalization_matches_api_shape(self):
        self.assertEqual(
            normalize_schedule(schedule_items(for_group=False)),
            target_schedule(),
        )


if __name__ == "__main__":
    unittest.main()
