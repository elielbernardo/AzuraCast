#!/usr/bin/env python3
"""Structural contract tests for the Gospel Hits Liquidsoap schedule.

These tests validate the declared source graph and ordering. They do not
replace an on-air playback test with real station media.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCHEDULE = ROOT / "util/docker/stations/liquidsoap/gospelhits_schedule.liq"
CONFIG_WRITER = ROOT / "backend/src/Radio/Backend/Liquidsoap/ConfigWriter.php"

PROGRAMS = {
    "classic_hits": "playlist_classic_hits",
    "gospel_beats": "playlist_gospel_beats",
    "conexao_hits": "playlist_conexao_hits",
    "hits_brasil": "playlist_hits_brasil",
    "gospel_rock": "playlist_gospel_rock",
    "pop_hits": "playlist_pop_hits",
    "ultimo_volume": "playlist_ultimo_volume",
    "gospel_club": "playlist_gospel_club",
}


def uncommented(text: str) -> str:
    """Remove Liquidsoap comments while preserving quoted strings."""
    out = []
    in_string = False
    escaped = False
    in_comment = False
    for char in text:
        if in_comment:
            if char == "\n":
                in_comment = False
                out.append(char)
            continue
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            out.append(char)
        elif char == "#":
            in_comment = True
        else:
            out.append(char)
    return "".join(out)


def definition(text: str, name: str) -> str:
    """Return a complete top-level assignment, balancing (), [] and {}."""
    clean = uncommented(text)
    function_match = re.search(rf"(?m)^def\s+{re.escape(name)}\s*\([^\n]*\)\s*=", clean)
    if function_match:
        end_match = re.search(r"(?m)^end\s*$", clean[function_match.end():])
        if not end_match:
            raise AssertionError(f"Unterminated function definition: {name}")
        return clean[function_match.start():function_match.end() + end_match.end()]
    match = re.search(rf"(?m)^{re.escape(name)}\s*=\s*", clean)
    if not match:
        raise AssertionError(f"Missing definition: {name}")
    opening = clean.find("(", match.end())
    if opening < 0:
        raise AssertionError(f"Definition has no call expression: {name}")
    stack = []
    in_string = False
    escaped = False
    pairs = {")": "(", "]": "[", "}": "{"}
    for index in range(opening, len(clean)):
        char = clean[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "([{":
            stack.append(char)
        elif char in ")]}":
            if not stack or stack[-1] != pairs[char]:
                raise AssertionError(f"Unbalanced expression in {name}")
            stack.pop()
            if not stack:
                return clean[match.start():index + 1]
    raise AssertionError(f"Unterminated definition: {name}")


def playlist_refs(block: str) -> list[str]:
    return re.findall(r"\bplaylist_[A-Za-z0-9_]+\b", block)


class GospelHitsScheduleContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = SCHEDULE.read_text(encoding="utf-8")

    def test_request_source_uses_unique_local_variable_names(self):
        body = definition(self.schedule, "gh_source")
        for name in ("gh_audio", "gh_metadata", "gh_track_marks"):
            self.assertIn(name, body)
        self.assertNotRegex(
            body, r"let\s*\{\s*audio\s*,\s*metadata\s*,\s*track_marks"
        )

    def test_shared_commercial_block_has_three_ads_interleaved_by_two_jingles(self):
        body = definition(self.schedule, "gh_bloco_comercial")
        self.assertIn("rotate.merge(", body)
        refs = playlist_refs(body)
        expected = [
            "playlist_compartilhado___comerciais___saida_de_bloco",
            "playlist_compartilhado___comerciais___anuncios",
            "playlist_compartilhado___comerciais___vhts_entre_comerciais",
            "playlist_compartilhado___comerciais___anuncios",
            "playlist_compartilhado___comerciais___vhts_entre_comerciais",
            "playlist_compartilhado___comerciais___anuncios",
            "playlist_compartilhado___comerciais___volta_de_bloco",
        ]
        self.assertEqual(refs, expected)

    def test_each_regular_program_has_six_to_one_music_commercial_rotation(self):
        for program, playlist in PROGRAMS.items():
            with self.subTest(program=program):
                body = definition(self.schedule, f"gh_{program}")
                self.assertIn("rotate(", body)
                self.assertRegex(body, r"weights\s*=\s*\[\s*6\s*,\s*1\s*\]")
                self.assertIn(f"gh_source({playlist})", body)
                self.assertIn(f"gh_bloco_comercial_{program}", body)

    def test_each_program_commercial_block_has_break_and_return_and_three_ads(self):
        for program in PROGRAMS:
            with self.subTest(program=program):
                body = definition(self.schedule, f"gh_bloco_comercial_{program}")
                refs = playlist_refs(body)
                expected = [
                    f"playlist_vinhetas___{program}___03___break",
                    "playlist_compartilhado___comerciais___saida_de_bloco",
                    "playlist_compartilhado___comerciais___anuncios",
                    "playlist_compartilhado___comerciais___vhts_entre_comerciais",
                    "playlist_compartilhado___comerciais___anuncios",
                    "playlist_compartilhado___comerciais___vhts_entre_comerciais",
                    "playlist_compartilhado___comerciais___anuncios",
                    "playlist_compartilhado___comerciais___volta_de_bloco",
                    f"playlist_vinhetas___{program}___04___retorno",
                ]
                self.assertIn("rotate.merge(", body)
                self.assertEqual(refs, expected)

    def test_every_program_announcement_follows_the_first_ad_immediately(self):
        entries = [
            "super_sequencia", "classic_hits", "gospel_beats", "conexao_hits",
            "hits_brasil", "gospel_rock", "pop_hits", "ultimo_volume",
            "gospel_club", "gospel_club_sabado",
        ]
        for program in entries:
            with self.subTest(program=program):
                body = definition(self.schedule, f"gh_entrada_{program}")
                refs = playlist_refs(body)
                ads = "playlist_compartilhado___comerciais___anuncios"
                suffix = "gospel_club" if program == "gospel_club_sabado" else program
                announcement = f"playlist_vinhetas___{suffix}___02___avisos"
                self.assertEqual(refs.count(ads), 3)
                self.assertIn(announcement, refs)
                self.assertEqual(refs.index(announcement), refs.index(ads) + 1)
                self.assertEqual(
                    refs.count("playlist_compartilhado___comerciais___vhts_entre_comerciais"),
                    2,
                )

    def test_super_sequencia_has_no_internal_commercial_rotation(self):
        body = definition(self.schedule, "gh_programa_super_sequencia")
        self.assertIn("gh_entrada_super_sequencia", body)
        self.assertIn("gh_source(playlist_super_sequencia)", body)
        self.assertNotIn("gh_bloco_comercial", body)
        self.assertNotIn("playlist_compartilhado___comerciais___anuncios", body)

    def test_general_rotation_merges_each_song_with_a_bridge_and_uses_six_to_one(self):
        bridge = definition(self.schedule, "gh_musica_com_ponte")
        self.assertIn("rotate.merge(", bridge)
        self.assertEqual(
            playlist_refs(bridge),
            ["playlist_vinhetas_pontes_28rotacao_geral29"],
        )
        self.assertIn("radio", bridge)
        rotation = definition(self.schedule, "gh_rotacao_geral")
        self.assertRegex(rotation, r"weights\s*=\s*\[\s*6\s*,\s*1\s*\]")
        self.assertIn("gh_musica_com_ponte", rotation)
        self.assertIn("gh_bloco_comercial", rotation)

    def test_weekly_switch_contains_daily_super_sequencia_slot(self):
        body = definition(self.schedule, "gh_grade_semanal")
        self.assertIn("({12h-13h}, gh_programa_super_sequencia)", body)

    def test_configwriter_injects_schedule_after_autodj_and_before_request_queues(self):
        source = CONFIG_WRITER.read_text(encoding="utf-8")
        autodj = source.index("azuracast.enable_autodj(radio)")
        schedule_literal = source.index("gospelhits_schedule.liq")
        include = source.index("%include", schedule_literal)
        requests = source.index("$requestsQueueName", include)
        self.assertLess(autodj, schedule_literal)
        self.assertLess(schedule_literal, include)
        self.assertLess(include, requests)
        self.assertIn("is_file($schedulePath)", source)
        self.assertIn("is_readable($schedulePath)", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
