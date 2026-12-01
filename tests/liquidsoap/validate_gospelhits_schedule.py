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

    # Liquidsoap functions may contain nested if/end blocks. Match the function's
    # closing end instead of stopping at the first conditional end.
    depth = 1
    for token in re.finditer(r"\b(if|end)\b", clean[match.end():]):
        if token.group(1) == "if":
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                return clean[match.start():match.end() + token.end()]

    raise AssertionError(f"Unterminated function: {name}")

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

    def test_commercial_ads_are_unique_and_interleaved_with_two_distinct_jingles(self):
        path_key = function_block(self.schedule, "gh_path_key")
        self.assertIn('string.split(separator=":", arquivo)', path_key)
        self.assertIn('list.hd(partes) == "annotate"', path_key)
        self.assertNotIn("string.starts_with", path_key)
        unique = function_block(self.schedule, "gh_unique_paths")
        self.assertIn("list.fold(", unique)
        self.assertIn("list.exists(", unique)
        self.assertIn("gh_path_key(existente) == gh_path_key(arquivo)", unique)
        self.assertIn("list.append(unicos, [arquivo])", unique)
        selection = function_block(self.schedule, "gh_selecionar_anuncios_com_vhts")
        self.assertEqual(selection.count("gh_unique_paths(list.filter("), 2)
        self.assertEqual(selection.count("playlist.files("), 2)
        self.assertEqual(selection.count('mime_type="audio/x-mpegurl"'), 2)
        self.assertNotIn("file.lines(", selection)
        self.assertIn("list.shuffle(anuncios)", selection)
        self.assertIn("list.shuffle(vhts)", selection)
        self.assertIn("list.prefix(3", selection)
        self.assertIn("list.prefix(2", selection)
        self.assertIn("list.hd(anuncios_sorteados)", selection)
        self.assertIn("list.hd(vhts_sorteadas)", selection)
        self.assertIn("list.length(anuncios) < 3 or list.length(vhts) < 2", selection)
        body = function_block(self.schedule, "gh_bloco_anuncios_com_vhts")
        self.assertIn("gh_selecionar_anuncios_com_vhts()", body)
        self.assertIn("list.length(midias) != 5", body)
        self.assertIn("playlist.list(", body)
        self.assertIn('mode="normal"', body)
        self.assertIn("loop=false", body)
        self.assertIn("prefetch=5", body)
        self.assertIn('id_bloco = "gh_anuncios_vhts_bloco_"', body)
        self.assertIn("id=id_bloco", body)
        self.assertIn("string(gh_once_counter())", body)
        self.assertIn("source.fail()", body)

    def test_runtime_smoke_covers_top_hits_advanced_rotation_and_ordered_program_opening(self):
        smoke = (ROOT / "tests/liquidsoap/gospelhits-commercial-runtime-smoke.liq").read_text(encoding="utf-8")
        self.assertIn("gh_selecionar_anuncios_com_vhts()", smoke)
        self.assertIn("assert(list.length(selected) == 5)", smoke)
        self.assertIn("gh_program_return_smoke", smoke)
        self.assertIn("gh_program_return_track_seen", smoke)
        self.assertIn("== 8", smoke)
        self.assertIn("gh_top_hits_track_seen", smoke)
        self.assertNotIn("gh_append_null_stress", smoke)
        self.assertIn("gh_entry_program_smoke", smoke)
        self.assertIn("metadata[\"filename\"]", smoke)
        self.assertIn("announcement.wav", smoke)
        self.assertIn("ad-1.wav", smoke)
        self.assertIn("jingle-1.wav", smoke)
        self.assertIn("Classic Hits Announcement", smoke)
        self.assertIn("Classic Hits Opening", smoke)
        self.assertIn("Classic Hits First Music", smoke)
        self.assertIn("== 36", smoke)
        self.assertIn("== 59", smoke)
        self.assertIn("output.dummy", smoke)

        stress = (ROOT / "tests/liquidsoap/gospelhits-append-lifecycle-smoke.liq").read_text(encoding="utf-8")
        self.assertIn("gh_append_noop = source.fail()", stress)
        self.assertIn("fun (_) -> gh_append_noop", stress)
        self.assertIn("== 500", stress)
        self.assertIn("isolated shared no-append lifecycle passed: 500 callbacks", stress)
        self.assertIn("settings.request.leak_warning := 1000", stress)

    def test_commercial_block_is_one_finite_sequence_with_guaranteed_return(self):
        body = function_block(self.schedule, "gh_bloco_comercial_finito")
        self.assertEqual(body.count("sequence("), 1)
        self.assertIn("merge=false", body)
        self.assertIn("single_track=false", body)
        self.assertIn("gh_bloco_anuncios_com_vhts()", body)
        self.assertIn('gh_once_m3u("playlist_compartilhado___comerciais___saida_de_bloco.m3u", "normal")', body)
        self.assertIn('gh_once_m3u("playlist_compartilhado___comerciais___volta_de_bloco.m3u", "normal")', body)
        self.assertIn('gh_once_m3u(arquivo_break, "normal")', body)
        self.assertIn("gh_retorno_programa(arquivo_retorno)", body)
        self.assertNotIn('gh_once_m3u(arquivo_retorno, "normal")', body)

    def test_program_return_loader_builds_a_validated_finite_source(self):
        body = function_block(self.schedule, "gh_retorno_programa")
        self.assertIn("playlist.files(", body)
        self.assertIn("list.length(arquivos_retorno) == 0", body)
        self.assertIn("playlist.list(", body)
        self.assertIn('id_retorno = "gh_retorno_programa_"', body)
        self.assertIn('mode="normal"', body)
        self.assertIn("loop=false", body)
        self.assertIn("prefetch=1", body)
        self.assertIn("gh_source(", body)
        self.assertIn("arquivo_retorno", body)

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
        commercial = function_block(self.schedule, "gh_bloco_comercial_finito")
        self.assertIn("gh_once_counter := gh_once_counter() + 1", commercial)
        self.assertIn('id_comercial = "gh_comercial_finito_" ^ string(gh_once_counter())', commercial)
        self.assertIn("id=id_comercial", commercial)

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

    def test_general_rotation_uses_advanced_playlist_source_and_shared_finite_block(self):
        autodj = assignment_block(self.schedule, "gh_autodj_rotacao_geral")
        self.assertEqual(autodj.strip(), "gh_autodj_rotacao_geral = playlist_rotacao_geral")
        body = assignment_block(self.schedule, "gh_rotacao_geral")
        self.assertIn("gh_musica_com_ponte_e_comercial(", body)
        self.assertIn("gh_autodj_rotacao_geral", body)
        self.assertIn('""', body)
        smoke = (ROOT / "tests/liquidsoap/gospelhits-commercial-runtime-smoke.liq").read_text(encoding="utf-8")
        self.assertIn("gh_rotacao_geral", smoke)
        self.assertIn("Advanced rotation source continuity passed: 5 tracks", smoke)

    def test_program_entry_sources_are_fully_consumed_before_program_music(self):
        entries = [
            "super_sequencia", "classic_hits", "gospel_beats", "conexao_hits",
            "hits_brasil", "gospel_rock", "pop_hits", "ultimo_volume",
            "gospel_club", "gospel_club_sabado", "top_hits",
        ]
        for name in entries:
            with self.subTest(program=name):
                entry = assignment_block(self.schedule, f"gh_entrada_{name}")
                self.assertIn("merge=false", entry)
                self.assertIn("single_track=false", entry)
        for name in entries:
            with self.subTest(program=name):
                program = assignment_block(self.schedule, f"gh_programa_{name}")
                self.assertIn("single_track=false", program)
                self.assertIn(f"gh_entrada_{name}", program)

    def test_schedule_does_not_fall_back_to_autodj_during_a_program_or_ad_block(self):
        grade = assignment_block(self.schedule, "gh_grade_semanal")
        self.assertIn("({true}, gh_fechamento_diario)", grade)
        self.assertIn("radio = mksafe(gh_grade_semanal)", self.schedule)
        self.assertNotIn("radio = fallback(", self.schedule)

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

    def test_top_hits_replays_one_26_track_cycle_and_breaks_after_six_chart_songs(self):
        callback = function_block(self.schedule, "gh_top_hits_after_track")
        self.assertIn("gh_top_hits_counter() == 16", callback)
        self.assertIn("gh_top_hits_counter() >= 26", callback)
        self.assertIn("gh_bloco_comercial_finito(", callback)
        self.assertIn("gh_append_noop", callback)
        self.assertNotIn("null", callback)
        self.assertNotIn("source.blank()", callback)
        self.assertIn('playlist_break_top_hits.m3u', callback)
        self.assertIn('playlist_volta_de_broco_top_hits.m3u', callback)
        self.assertIn('gh_top_hits_closing', callback)
        # The chart source is finite: loop=false stops naturally after the
        # 26 VHT/song entries. The closeout is emitted by the append callback,
        # not by the former closing.on_position request mechanism.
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
