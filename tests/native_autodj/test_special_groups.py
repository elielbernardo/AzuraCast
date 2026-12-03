import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "util" / "scripts" / "configure_gospelhits_special_groups.py"
spec = importlib.util.spec_from_file_location("gospelhits_special_groups", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class SpecialGroupPlanTests(unittest.TestCase):
    def test_opening_closing_and_pre_show_windows(self):
        source = [{
            "start_time": 1200,
            "end_time": 1300,
            "start_date": None,
            "end_date": None,
            "days": [1, 2, 3, 4, 5, 6, 7],
        }]

        opening = module.make_schedule(source, "opening")[0]
        closing = module.make_schedule(source, "closing")[0]
        pre = module.make_schedule(source, "pre")[0]

        self.assertEqual((opening["start_time"], opening["end_time"]), (1200, 1215))
        self.assertEqual((closing["start_time"], closing["end_time"]), (1258, 1300))
        self.assertEqual((pre["start_time"], pre["end_time"]), (1150, 1200))
        self.assertTrue(pre["loop_once"])
        self.assertTrue(pre["reset_queue_recursive"])

    def test_overnight_closing_window(self):
        self.assertEqual(module.shift_time(0, -2), 2358)

    def test_program_plan_alternates_music_and_own_bridge(self):
        dump = {
            "playlists": [
                {"ref":"rotação_geral","name":"ROTAÇÃO GERAL","media":[{"media_ref":"rotation-song"}],"schedules":[]},
                {"ref":"vinhetas_pontes_(rotação_geral)","name":"VINHETAS PONTES (ROTAÇÃO GERAL)","media":[{"media_ref":"rotation-jingle"}],"schedules":[]},
                {"ref":"super_sequência","name":"SUPER SEQUÊNCIA","media":[{"media_ref":"song"}],
                 "schedules":[{"start_time":1200,"end_time":1300,"days":[1,2,3,4,5,6,7]}]},
                {"ref":"vhts__super_sequência","name":"VHTS – SUPER SEQUÊNCIA","media":[{"media_ref":"jingle"}],"schedules":[]},
                {"ref":"vinhetas_-_super_sequencia_-_01_-_abertura","name":"VINHETAS - SUPER SEQUENCIA - 01 - ABERTURA","media":[{"media_ref":"open"}],"schedules":[]},
                {"ref":"vinhetas_-_super_sequencia_-_02_-_avisos","name":"VINHETAS - SUPER SEQUENCIA - 02 - AVISOS","media":[{"media_ref":"notice"}],"schedules":[]},
                {"ref":"vinhetas_-_super_sequencia_-_05_-_encerramento","name":"VINHETAS - SUPER SEQUENCIA - 05 - ENCERRAMENTO","media":[{"media_ref":"close"}],"schedules":[]},
                {"ref":"institucional","name":"INSTITUCIONAL","media":[{"media_ref":"institutional"}],"schedules":[]},
                {"ref":"hora_certa","name":"HORA CERTA","media":[{"media_ref":"hour"}],"schedules":[]},
                {"ref":"vinhetas_entre_bloco_comercial","name":"VINHETAS ENTRE BLOCO COMERCIAL","media":[{"media_ref":"between"}],"schedules":[]},
                {"ref":"entrada_de_bloco_comercial","name":"ENTRADA DE BLOCO COMERCIAL","media":[{"media_ref":"entry"}],"schedules":[]},
                {"ref":"saida_de_bloco_comercial","name":"SAIDA DE BLOCO COMERCIAL","media":[{"media_ref":"exit"}],"schedules":[]},
            ]
        }
        live = {
            module.norm(item["name"]): {"id":index+100,"name":item["name"],"source":"songs"}
            for index,item in enumerate(dump["playlists"])
        }
        live[module.norm("ROTAÇÃO GERAL")].update({"id":85,"schedule_items":[
            {"start_time":800,"end_time":1200,"days":[1,2,3,4,5]}
        ]})
        live[module.norm("VINHETAS PONTES (ROTAÇÃO GERAL)")].update({"id":151})
        live[module.norm("INSTITUCIONAL")].update({"id":168})
        live[module.norm("ENTRADA DE BLOCO COMERCIAL")].update({"id":169})
        live[module.norm("SAIDA DE BLOCO COMERCIAL")].update({"id":170})

        plan = module.build_plan(dump, live)
        self.assertEqual(len(plan["plans"]), 1)
        rotation = plan["rotation_group"]
        self.assertEqual(rotation["name"], "GH AUTO - ROTAÇÃO GERAL")
        self.assertEqual([m["id"] for m in rotation["members"]], [85, 151])
        self.assertEqual(rotation["payload"]["schedule_items"][0]["start_time"], 800)
        self.assertEqual(rotation["updates"][151]["type"], "default")
        self.assertEqual(rotation["updates"][151]["play_per_songs"], 0)
        self.assertEqual(rotation["updates"][151]["schedule_items"], [])
        show = plan["plans"][0]
        self.assertEqual(
            [m["id"] for m in show["groups"][0]["members"]],
            [102, 103],
        )
        self.assertEqual(
            [m["id"] for m in show["groups"][1]["members"]],
            [169, 168, 105, 170],
        )
        self.assertEqual([g["key"] for g in show["groups"]], ["main", "pre"])
        self.assertEqual(show["groups"][0]["payload"]["schedule_items"][0]["start_time"], 1200)
        self.assertTrue(show["groups"][1]["payload"]["schedule_items"][0]["loop_once"])

    def test_live_playlist_discovery_uses_full_station_inventory(self):
        class FakeApi:
            def request(self, method, path):
                self.called = (method, path)
                return [
                    {"id": 85, "station_id": 2, "name": "ROTAÇÃO GERAL"},
                    {"id": 147, "station_id": 2, "name": "BLOCO COMERCIAL"},
                    {"id": 168, "station_id": 2, "name": "INSTITUCIONAL"},
                    {"id": 608, "station_id": 2, "name": "TOP HITS"},
                ]

        api = FakeApi()
        live = module.resolve_live_ids(api)

        self.assertEqual(api.called, ("GET", "/station/2/playlists"))
        self.assertEqual(live[module.norm("INSTITUCIONAL")]["id"], 168)
        self.assertEqual(live[module.norm("TOP HITS")]["id"], 608)

    def test_live_playlist_discovery_accepts_results_envelope(self):
        class FakeApi:
            def request(self, method, path):
                return {"results": [
                    {"id": 168, "station_id": 2, "name": "INSTITUCIONAL"},
                ]}

        live = module.resolve_live_ids(FakeApi())
        self.assertEqual(live[module.norm("INSTITUCIONAL")]["id"], 168)

    def test_live_playlist_discovery_ignores_other_stations_and_invalid_ids(self):
        class FakeApi:
            def request(self, method, path):
                return [
                    {"id": 168, "station_id": 1, "name": "INSTITUCIONAL"},
                    {"id": "invalid", "station_id": 2, "name": "INSTITUCIONAL"},
                    {"id": 169, "station_id": 2, "name": "ENTRADA DE BLOCO COMERCIAL"},
                ]

        live = module.resolve_live_ids(FakeApi())
        self.assertNotIn(module.norm("INSTITUCIONAL"), live)
        self.assertIn(module.norm("ENTRADA DE BLOCO COMERCIAL"), live)

    def test_live_playlist_discovery_rejects_ambiguous_duplicate_names(self):
        class FakeApi:
            def request(self, method, path):
                return [
                    {"id": 168, "station_id": 2, "name": "INSTITUCIONAL"},
                    {"id": 268, "station_id": 2, "name": "INSTITUCIONAL"},
                ]

        with self.assertRaises(module.SetupError):
            module.resolve_live_ids(FakeApi())

    def test_live_playlist_discovery_rejects_unexpected_response(self):
        class FakeApi:
            def request(self, method, path):
                return {"unexpected": []}

        with self.assertRaises(module.SetupError):
            module.resolve_live_ids(FakeApi())

    def test_protected_rotation_and_institutional_group_are_verified(self):
        live = {
            module.norm("ROTAÇÃO GERAL"): {
                "id": 85, "name": "ROTAÇÃO GERAL", "source": "songs"
            },
            module.norm("BLOCO COMERCIAL"): {
                "id": 147, "name": "BLOCO COMERCIAL", "source": "playlists",
                "type": "once_per_x_songs", "play_per_songs": 6, "backend_options": ["merge"]
            },
        }
        module.verify_protected_playlists(live)
        live[module.norm("BLOCO COMERCIAL")]["play_per_songs"] = 30
        with self.assertRaises(module.SetupError):
            module.verify_protected_playlists(live)

    def test_shared_playlist_dependencies_do_not_include_global_block_internals(self):
        self.assertEqual(set(module.SHARED), {"institutional", "entry", "exit"})

    def test_top_hits_is_in_inventory_but_skipped_without_music(self):
        top_hits = next(show for show in module.SHOWS if show["key"] == "top_hits")
        self.assertEqual(top_hits["music"], "top_hits")
        dump = {
            "playlists": [
                {"ref":"rotação_geral","name":"ROTAÇÃO GERAL","media":[{"media_ref":"r"}]},
                {"ref":"vinhetas_pontes_(rotação_geral)","name":"VINHETAS PONTES (ROTAÇÃO GERAL)","media":[{"media_ref":"v"}]},
                {"ref":"institucional","name":"INSTITUCIONAL","media":[{"media_ref":"i"}]},
                {"ref":"entrada_de_bloco_comercial","name":"ENTRADA DE BLOCO COMERCIAL","media":[{"media_ref":"e"}]},
                {"ref":"saida_de_bloco_comercial","name":"SAIDA DE BLOCO COMERCIAL","media":[{"media_ref":"s"}]},
                {"ref":"top_hits","name":"TOP HITS","media":[],"schedules":[{"start_time":1000,"end_time":1100,"days":[6]}]},
            ]
        }
        live = {
            module.norm(item["name"]): {"id":200+index,"name":item["name"],"source":"songs"}
            for index,item in enumerate(dump["playlists"])
        }
        live[module.norm("ROTAÇÃO GERAL")].update({"id":85,"schedule_items":[
            {"start_time":0,"end_time":1200,"days":[1,2,3,4,5,6,7]}
        ]})
        live[module.norm("VINHETAS PONTES (ROTAÇÃO GERAL)")].update({"id":151})
        live[module.norm("INSTITUCIONAL")].update({"id":168})
        live[module.norm("ENTRADA DE BLOCO COMERCIAL")].update({"id":169})
        live[module.norm("SAIDA DE BLOCO COMERCIAL")].update({"id":170})
        plan = module.build_plan(dump, live)
        self.assertEqual(plan["plans"], [])
        self.assertTrue(any("TOP HITS" in item for item in plan["skipped"]))


if __name__ == "__main__":
    unittest.main()
