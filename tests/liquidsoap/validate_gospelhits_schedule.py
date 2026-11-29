#!/usr/bin/env python3
"""Structural contracts for the Gospel Hits Liquidsoap 2.4.6 schedule.

These tests complement the Liquidsoap interpreter smoke test. They do not
replace an on-air playback test with the station's real media.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEDULE = ROOT / "util/docker/stations/liquidsoap/gospelhits_schedule.liq"
CONFIG_WRITER = ROOT / "backend/src/Radio/Backend/Liquidsoap/ConfigWriter.php"

PROGRAMS = {
    "classic_hits": ("playlist_classic_hits", "playlist_vhts__classic_hits.m3u"),
    "gospel_beats": ("playlist_gospel_beats", "playlist_vhts__gospel_beats.m3u"),
    "conexao_hits": ("playlist_conexao_hits", "playlist_vhts__conexao_hits.m3u"),
    "hits_brasil": ("playlist_hits_brasil", "playlist_vhts__hits_brasil.m3u"),
    "gospel_rock": ("playlist_gospel_rock", "playlist_vhts__gospel_rock.m3u"),
    "pop_hits": ("playlist_pop_hits", "playlist_vhts__pop_hits.m3u"),
    "ultimo_volume": ("playlist_ultimo_volume", "playlist_vhts__ultimo_volume.m3u"),
    "gospel_club": ("playlist_gospel_club", "playlist_vhts__gospel_club.m3u"),
}

def uncommented(text: str) -> str:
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

def function_block(text: str, name: str) -> str:
    clean = uncommented(text)
    match = re.search(rf"(?m)^def\s+{re.escape(name)}\s*\([^\n]*\)\s*=", clean)
    if not match:
        raise AssertionError(f"Missing function: {name}")
    end = re.search(r"(?m)^end\s*$", clean[match.end():])
    if not end:
        raise AssertionError(f"Unterminated function: {name}")
    return clean[match.start():match.end() + end.end()]

def assignment_block(text: str, name: str) -> str:
    clean = uncommented(text)
    match = re.search(rf"(?m)^{re.escape(name)}\s*=\s*", clean)
    if not match:
        raise AssertionError(f"Missing assignment: {name}")
    start = clean.find("(", match.end())
    if start < 0:
        return clean[match.start():clean.find("\n", match.start())]
    stack = []
    in_string = False
    escaped = False
    pairs = {")": "(", "]": "[", "}": "{"}
    for index in range(start, len(clean)):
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
                raise AssertionError(f"Unbalanced assignment: {name}")
            stack.pop()
            if not stack:
                return clean[match.start():index + 1]
    raise AssertionError(f"Unterminated assignment: {name}")

class GospelHitsScheduleContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = SCHEDULE.read_text(encoding="utf-8")

    def test_no_rotate_merge_can_make_the_commercial_block_loop(self):
        self.assertNotIn("rotate.merge(", self.schedule)

    def test_one_shot_playlist_factory_creates_fresh_sources(self):
        body = function_block(self.schedule, "gh_once_m3u")
        self.assertIn("gh_once_counter := gh_once_counter() + 1", body)
        self.assertIn('"gh_once_" ^ string(gh_once_counter())', body)
        self.assertIn("once(", body)
        self.assertIn("playlist(", body)
        self.assertIn("azuracast.utilities.drop_metadata(", body)

    def test_commercial_block_is_a_finite_sequence(self):
        body = function_block(self.schedule, "gh_bloco_comercial_finito")
        self.assertEqual(body.count("sequence("), 2)
        self.assertIn("merge=true", body)
        self.assertEqual(body.count('gh_once_m3u("playlist_compartilhado___comerciais___anuncios.m3u"'), 6)
        self.assertEqual(body.count('gh_once_m3u("playlist_compartilhado___comerciais___vhts_entre_comerciais.m3u"'), 4)
        self.assertIn('gh_once_m3u(arquivo_break, "normal")', body)
        self.assertIn('gh_once_m3u(arquivo_retorno, "normal")', body)
        self.assertEqual(body.count('gh_once_m3u("playlist_compartilhado___comerciais___vhts_entre_comerciais.m3u", "normal")'), 4)

    def test_sixth_music_goes_directly_to_commercial_without_bridge(self):
        body = function_block(self.schedule, "gh_append_callback")
        self.assertIn("contador := contador() + 1", body)
        self.assertIn("contador() >= 6", body)
        self.assertIn("contador := 0", body)
        self.assertIn('gh_once_m3u(arquivo_ponte, "random")', body)
        self.assertIn("gh_bloco_comercial_finito(arquivo_break, arquivo_retorno)", body)

        sixth_branch = body.split("if contador() >= 6 then", 1)[1].split("else", 1)[0]
        first_five_branch = body.split("else", 1)[1].rsplit("end", 1)[0]
        self.assertIn("gh_bloco_comercial_finito(arquivo_break, arquivo_retorno)", sixth_branch)
        self.assertNotIn("gh_once_m3u(arquivo_ponte", sixth_branch)
        self.assertIn('gh_once_m3u(arquivo_ponte, "random")', first_five_branch)

    def test_append_counts_only_music_source_tracks(self):
        body = function_block(self.schedule, "gh_musica_com_ponte_e_comercial")
        self.assertIn("append(", body)
        self.assertIn("merge=false", body)
        self.assertIn("gh_source(musica)", body)
        self.assertIn("gh_append_callback(", body)
        self.assertIn('id="gh_comercial_finito_" ^ arquivo_break', function_block(self.schedule, "gh_bloco_comercial_finito"))

    def test_every_regular_program_uses_its_own_music_and_bridge_playlist(self):
        for name, (music, bridge) in PROGRAMS.items():
            with self.subTest(program=name):
                body = assignment_block(self.schedule, f"gh_{name}")
                self.assertIn("gh_musica_com_ponte_e_comercial(", body)
                self.assertIn(music, body)
                self.assertIn(bridge, body)
                self.assertIn(f"playlist_vinhetas___{name}___03___break.m3u", body)
                self.assertIn(f"playlist_vinhetas___{name}___04___retorno.m3u", body)

    def test_super_sequencia_has_bridges_but_no_internal_commercials(self):
        body = function_block(self.schedule, "gh_musica_com_ponte_sem_comercial")
        self.assertIn("append(", body)
        self.assertIn("gh_once_m3u(arquivo_ponte", body)
        self.assertNotIn("gh_bloco_comercial_finito", body)
        program = assignment_block(self.schedule, "gh_programa_super_sequencia")
        self.assertIn("gh_super_sequencia_musical", program)

    def test_general_rotation_uses_buffered_autodj_and_shared_finite_commercial_block(self):
        body = assignment_block(self.schedule, "gh_rotacao_geral")
        self.assertIn("gh_musica_com_ponte_e_comercial_bufferizada(", body)
        self.assertIn("radio", body)
        self.assertIn('""', body)

        buffered = function_block(self.schedule, "gh_musica_com_ponte_e_comercial_bufferizada")
        self.assertIn("buffer(", buffered)
        self.assertIn('id="gh_rotacao_geral_autodj_buffer"', buffered)
        self.assertIn("buffer=2.0", buffered)
        self.assertIn("max=10.0", buffered)
        self.assertIn("replay_metadata=true", buffered)
        self.assertIn("gh_source(musica)", buffered)
        self.assertIn("append(", buffered)
        self.assertIn("gh_append_callback(", buffered)

    def test_program_announcements_follow_the_first_commercial_spot(self):
        entries = [
            "super_sequencia", "classic_hits", "gospel_beats", "conexao_hits",
            "hits_brasil", "gospel_rock", "pop_hits", "ultimo_volume",
            "gospel_club", "gospel_club_sabado",
        ]
        for program in entries:
            with self.subTest(program=program):
                body = assignment_block(self.schedule, f"gh_entrada_{program}")
                items = re.findall(r"playlist_[A-Za-z0-9_]+", body)
                ad = "playlist_compartilhado___comerciais___anuncios"
                suffix = "gospel_club" if program == "gospel_club_sabado" else program
                announcement = f"playlist_vinhetas___{suffix}___02___avisos"
                self.assertEqual(items.count(ad), 3)
                self.assertIn(announcement, items)
                self.assertEqual(items.index(announcement), items.index(ad) + 1)

    def test_top_hits_replays_one_26_entry_cycle_and_breaks_after_six_songs(self):
        callback = function_block(self.schedule, "gh_top_hits_after_track")
        self.assertIn("gh_top_hits_counter() == 12", callback)
        self.assertNotIn("gh_top_hits_counter() == 16", callback)
        self.assertIn("gh_top_hits_counter() >= 26", callback)
        self.assertIn("gh_bloco_comercial_finito(", callback)
        self.assertIn("source.fail()", callback)
        self.assertNotIn("source.blank()", callback)
        self.assertNotIn("\\n      null\\n", callback)
        self.assertIn('playlist_break_top_hits.m3u', callback)
        self.assertIn('playlist_volta_de_broco_top_hits.m3u', callback)
        self.assertIn('gh_top_hits_closing', callback)

        # Exact generated layout: VHT then song, repeated 13 times.
        # The callback counts every playlist entry, including each VHT.
        entries = [kind for _ in range(13) for kind in ("vht", "song")]
        break_position = 12
        close_position = 26
        self.assertEqual(len(entries), 26)
        self.assertEqual(entries[:break_position].count("song"), 6)
        self.assertEqual(entries[break_position:].count("song"), 7)
        self.assertEqual(entries[close_position - 1], "song")
        self.assertEqual(close_position, len(entries))

        # The chart source is finite: loop=false stops after 26 entries.
        # The closeout is emitted by the append callback.
        self.assertNotIn('closing.on_position', self.schedule)
        self.assertNotIn('remaining=true', self.schedule)
        self.assertNotIn('position=0.0', self.schedule)
        self.assertIn('gh_top_hits_completed := true', self.schedule)
        self.assertIn('playlist_encerramento_top_hits.m3u', self.schedule)

        musical = assignment_block(self.schedule, "gh_top_hits_musical")
        self.assertNotIn("loop=true", musical)
        self.assertIn('loop=false', musical)
        self.assertIn('reload_mode="watch"', musical)
        self.assertIn('gh_playlist_dir ^ "playlist_top_hits.m3u"', musical)
        self.assertIn("gh_top_hits_after_track", musical)
        self.assertNotIn('gh_once_m3u("playlist_top_hits.m3u"', musical)

        program = assignment_block(self.schedule, "gh_programa_top_hits")
        self.assertIn("gh_entrada_top_hits", program)
        self.assertIn("gh_top_hits_musical", program)
        entry = assignment_block(self.schedule, "gh_entrada_top_hits")
        self.assertIn('playlist_abertura_top_hits.m3u', entry)
        self.assertIn('playlist_aviso___top_hits.m3u', entry)

    def test_top_hits_entry_announcement_follows_first_commercial_spot(self):
        entry = assignment_block(self.schedule, "gh_entrada_top_hits")
        items = re.findall(r"playlist_[A-Za-z0-9_]+", entry)
        ad = "playlist_compartilhado___comerciais___anuncios"
        announcement = "playlist_aviso___top_hits"
        self.assertEqual(items.count(ad), 3)
        self.assertEqual(items.index(announcement), items.index(ad) + 1)

    def test_top_hits_updater_builds_chart_and_three_audience_ranked_highlights(self):
        task = (ROOT / "backend/src/Sync/Task/UpdateTopHitsPlaylistTask.php").read_text(encoding="utf-8")
        self.assertIn("REQUIRED_SONGS = 10", task)
        self.assertIn("REQUIRED_VHTS = 13", task)
        self.assertIn("HIGHLIGHT_WINDOW_DAYS = 30", task)
        self.assertIn("REQUIRED_VHTS = 13", task)
        self.assertIn("MIN_AUDIENCE_PLAYS = 3", task)
        self.assertIn("getMostListenedMediaInPlaylist", task)
        self.assertIn("getMostPlayedMediaInPlaylist", task)
        self.assertIn("vhts__top_hits", task)
        self.assertIn("aviso_-_top_hits", task)
        self.assertIn("break_top_hits", task)
        self.assertIn("volta_de_broco_top_hits", task)
        self.assertIn("encerramento_top_hits", task)
        self.assertIn("getMostListenedMediaInPlaylist", task)
        self.assertIn("getMostPlayedMediaInPlaylist", task)
        self.assertIn("array_reverse($ranking)", task)
        self.assertIn("$orderedMedia[] = $vhtTracks[$vhtName]", task)
        self.assertIn("'playlist_entries' => count($orderedMedia)", task)
        self.assertIn("top_hits_ready", task)
        self.assertIn("if (!$force && '6 9' !== $nowLocal->format('N G'))", task)

        ordered_pairs_start = task.index("$orderedPairs = [")
        ordered_pairs_end = task.index("];", ordered_pairs_start)
        ordered_pairs = task[ordered_pairs_start:ordered_pairs_end]
        pair_order = re.findall(r"\['(vht\d+|destaque_[a-z_]+)'", ordered_pairs)
        self.assertEqual(
            pair_order,
            [
                "vht10", "vht9", "vht8", "vht7", "vht6", "vht5",
                "destaque_classic_hits", "destaque_gospel_beats", "destaque_gospel_club",
                "vht4", "vht3", "vht2", "vht1",
            ],
        )

        for vht in [
            "radio gospel hits - vht1", "radio gospel hits - vht2",
            "radio gospel hits - vht3", "radio gospel hits - vht4",
            "radio gospel hits - vht5", "radio gospel hits - vht6",
            "radio gospel hits - vht7", "radio gospel hits - vht8",
            "radio gospel hits - vht9", "radio gospel hits - vht10",
            "radio gospel hits - destaque classic hits",
            "radio gospel hits - destaque gospel beats",
            "radio gospel hits - destaque gospel club",
        ]:
            with self.subTest(vht=vht):
                self.assertIn(vht, task)

        history = (ROOT / "backend/src/Entity/Repository/SongHistoryRepository.php").read_text(encoding="utf-8")
        self.assertIn("getMostListenedMediaInPlaylist", history)
        self.assertIn("AVG(", history)
        self.assertIn("sh.listeners_start", history)
        self.assertIn("sh.listeners_end", history)
        self.assertIn("COALESCE(sh.listeners_start, 0) > 0", history)
        self.assertIn("getMostPlayedMediaInPlaylist", history)
        self.assertIn("sh.playlist = :playlist", history)
        self.assertIn("sh.timestamp_end >= :start", history)
        self.assertIn("average_listeners", history)
        self.assertIn("minimumAudiencePlays", history)
        self.assertIn("getMostPlayedMediaInPlaylist", history)

    def test_top_hits_only_activates_saturday_before_noon_when_ready(self):
        body = assignment_block(self.schedule, "gh_grade_semanal")
        self.assertIn('time.predicate("6w and 10h-11h")', self.schedule)
        self.assertIn("gh_top_hits_started", self.schedule)
        self.assertIn("gh_top_hits_completed", self.schedule)
        self.assertIn("gh_top_hits_ready", body)
        self.assertIn("gh_programa_top_hits", body)

    def test_weekly_schedule_keeps_daily_super_sequencia(self):
        body = assignment_block(self.schedule, "gh_grade_semanal")
        self.assertIn("({12h-13h}, gh_programa_super_sequencia)", body)

    def test_configwriter_keeps_schedule_after_autodj_and_before_request_queues(self):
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
