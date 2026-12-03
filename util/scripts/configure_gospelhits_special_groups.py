#!/usr/bin/env python3
"""Create native AutoDJ groups for Gospel Hits special programs.

Dry-run is the default. This script only targets station 2 (Gospel Hits).
It never edits station 1 or the existing institutional block group. It places
the general rotation and its bridge inside a scheduled native wrapper group.
It resolves live playlist IDs from the complete station playlist
inventory endpoint (GET /api/station/2/playlists), never from a guessed ID range.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

STATION_ID = 2
STATE_DEFAULT = "/root/gospelhits-special-groups-state.json"
BACKUP_PREFIX = "backup-gospelhits-special-groups-"
ROTATION_GROUP_KEY = "rotation:main"
ROTATION_GROUP_NAME = "GH AUTO - ROTAÇÃO GERAL"
ROTATION_NAME = "ROTAÇÃO GERAL"
ROTATION_BRIDGE_NAME = "VINHETAS PONTES (ROTAÇÃO GERAL)"

SHOWS = [
    {"key":"super_sequencia","name":"SUPER SEQUÊNCIA","music":"super_sequência","bridge":"vhts__super_sequência","opening":"vinhetas_-_super_sequencia_-_01_-_abertura","notice":"vinhetas_-_super_sequencia_-_02_-_avisos","closing":"vinhetas_-_super_sequencia_-_05_-_encerramento","break":None,"return":None},
    {"key":"classic_hits","name":"CLASSIC HITS","music":"classic_hits","bridge":"vhts__classic_hits","opening":"vinhetas_-_classic_hits_-_01_-_abertura","notice":"vinhetas_-_classic_hits_-_02_-_avisos","closing":"vinhetas_-_classic_hits_-_05_-_encerramento","break":"vinhetas_-_classic_hits_-_03_-_break","return":"vinhetas_-_classic_hits_-_04_-_retorno"},
    {"key":"gospel_beats","name":"GOSPEL BEATS","music":"gospel_beats","bridge":"vhts__gospel_beats","opening":"vinhetas_-_gospel_beats_-_01_-_abertura","notice":"vinhetas_-_gospel_beats_-_02_-_avisos","closing":"vinhetas_-_gospel_beats_-_05_-_encerramento","break":"vinhetas_-_gospel_beats_-_03_-_break","return":"vinhetas_-_gospel_beats_-_04_-_retorno"},
    {"key":"conexao_hits","name":"CONEXÃO HITS","music":"conexão_hits","bridge":"vhts__conexão_hits","opening":"vinhetas_-_conexao_hits_-_01_-_abertura","notice":"vinhetas_-_conexao_hits_-_02_-_avisos","closing":"vinhetas_-_conexao_hits_-_05_-_encerramento","break":"vinhetas_-_conexao_hits_-_03_-_break","return":"vinhetas_-_conexao_hits_-_04_-_retorno"},
    {"key":"hits_brasil","name":"HITS BRASIL","music":"hits_brasil","bridge":"vhts__hits_brasil","opening":"vinhetas_-_hits_brasil_-_01_-_abertura","notice":"vinhetas_-_hits_brasil_-_02_-_avisos","closing":"vinhetas_-_hits_brasil_-_05_-_encerramento","break":"vinhetas_-_hits_brasil_-_03_-_break","return":"vinhetas_-_hits_brasil_-_04_-_retorno"},
    {"key":"gospel_rock","name":"GOSPEL ROCK","music":"gospel_rock","bridge":"vhts__gospel_rock","opening":"vinhetas_-_gospel_rock_-_01_-_abertura","notice":"vinhetas_-_gospel_rock_-_02_-_avisos","closing":"vinhetas_-_gospel_rock_-_05_-_encerramento","break":"vinhetas_-_gospel_rock_-_03_-_break","return":"vinhetas_-_gospel_rock_-_04_-_retorno"},
    {"key":"pop_hits","name":"POP HITS","music":"pop_hits","bridge":"vhts__pop_hits","opening":"vinhetas_-_pop_hits_-_01_-_abertura","notice":"vinhetas_-_pop_hits_-_02_-_avisos","closing":"vinhetas_-_pop_hits_-_05_-_encerramento","break":"vinhetas_-_pop_hits_-_03_-_break","return":"vinhetas_-_pop_hits_-_04_-_retorno"},
    {"key":"ultimo_volume","name":"ÚLTIMO VOLUME","music":"último_volume","bridge":"vhts__ultimo_volume","opening":"vinhetas_-_ultimo_volume_-_01_-_abertura","notice":"vinhetas_-_ultimo_volume_-_02_-_avisos","closing":"vinhetas_-_ultimo_volume_-_05_-_encerramento","break":"vinhetas_-_ultimo_volume_-_03_-_break","return":"vinhetas_-_ultimo_volume_-_04_-_retorno"},
    {"key":"gospel_club","name":"GOSPEL CLUB","music":"gospel_club","bridge":"vhts__gospel_club","opening":"vinhetas_-_gospel_club_-_01_-_abertura","notice":"vinhetas_-_gospel_club_-_02_-_avisos","closing":"vinhetas_-_gospel_club_-_05_-_encerramento","break":"vinhetas_-_gospel_club_-_03_-_break","return":"vinhetas_-_gospel_club_-_04_-_retorno"},
    {"key":"top_hits","name":"TOP HITS","music":"top_hits","bridge":"vhts__top_hits","opening":"abertura_top_hits","notice":"aviso_-_top_hits","closing":"encerramento_top_hits","break":"break_top_hits","return":"volta_de_broco_top_hits"},
]

SHARED = {
    "institutional":"institucional",
    "entry":"entrada_de_bloco_comercial",
    "exit":"saida_de_bloco_comercial",
}

class SetupError(RuntimeError):
    pass

def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()

class Api:
    def __init__(self, base: str, key: str):
        parsed = urlparse(base)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise SetupError("AZURACAST_URL precisa ser uma URL HTTP(S) válida.")
        self.base = base.rstrip("/")
        if self.base.endswith("/api"):
            self.base = self.base[:-4]
        self.key = key

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        req = Request(self.base + "/api" + path, data=body, method=method, headers={
            "X-API-Key": self.key, "Authorization": "Bearer " + self.key,
            "Accept":"application/json", "Content-Type":"application/json",
            "User-Agent":"GospelHits-Special-AutoDJ-Setup/1.0",
        })
        try:
            with urlopen(req, timeout=25) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            if exc.code == 404:
                raise
            raise SetupError(f"{method} {path}: HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise SetupError(f"Falha de conexão: {exc}") from exc

    def get_playlist(self, playlist_id: int) -> dict[str, Any]:
        result = self.request("GET", f"/station/{STATION_ID}/playlist/{playlist_id}")
        if not isinstance(result, dict):
            raise SetupError(f"Resposta inválida para playlist {playlist_id}.")
        return result

    def update(self, playlist_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self.request("PUT", f"/station/{STATION_ID}/playlist/{playlist_id}", payload)

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = self.request("POST", f"/station/{STATION_ID}/playlists", payload)
        if not isinstance(result, dict) or not result.get("id"):
            raise SetupError("A API não retornou o ID do novo grupo.")
        return result

    def members(self, playlist_id: int, members: list[dict[str, Any]]) -> None:
        self.request("PUT", f"/station/{STATION_ID}/playlist/{playlist_id}/members", {"members":members})

    def delete(self, playlist_id: int) -> None:
        self.request("DELETE", f"/station/{STATION_ID}/playlist/{playlist_id}")

def schedules_from_export(entry: dict[str, Any]) -> list[dict[str, Any]]:
    return list(entry.get("schedules") or [])

def shift_time(code: int, minutes: int) -> int:
    total = (code // 100) * 60 + code % 100 + minutes
    total %= 1440
    return (total // 60) * 100 + total % 60

def make_schedule(source: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    result = []
    for item in source:
        start, end = int(item["start_time"]), int(item["end_time"])
        if mode == "show":
            a, b, once = start, end, False
        elif mode == "opening":
            a, b, once = start, shift_time(start, 15), False
        elif mode == "closing":
            a, b, once = shift_time(end, -2), end, False
        else:
            a, b, once = shift_time(start, -10), start, True
        result.append({
            "start_time":a, "end_time":b,
            "start_date":item.get("start_date"), "end_date":item.get("end_date"),
            "days":list(item.get("days") or []), "loop_once":once,
            "prevent_requests":False, "reset_queue_at_start":True,
            "reset_queue_recursive":True,
        })
    return result

def member(playlist_id: int, weight: int) -> dict[str, Any]:
    return {"id":playlist_id,"weight":weight,"consecutive_plays":0,
            "play_full_cycle":False,"allowed_requests":"none"}

def playlist_ref_map(dump: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["ref"]:item for item in dump.get("playlists",[])}

def resolve_live_ids(api: Api) -> dict[str, dict[str, Any]]:
    # Playlist IDs are database identifiers and may be outside any assumed range.
    # The station inventory endpoint is the authoritative source for live IDs.
    records = api.request("GET", f"/station/{STATION_ID}/playlists")
    if isinstance(records, dict):
        # Accept the direct list response and common API envelope shapes.
        for key in ("results", "playlists", "data", "items"):
            candidate = records.get(key)
            if isinstance(candidate, list):
                records = candidate
                break
    if not isinstance(records, list):
        raise SetupError(
            "A API não retornou a lista de playlists esperada em "
            "GET /api/station/2/playlists. Nenhuma alteração foi feita."
        )

    found: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        try:
            station_id = int(record.get("station_id", STATION_ID))
            playlist_id = int(record.get("id", 0))
        except (TypeError, ValueError):
            continue
        if station_id != STATION_ID or playlist_id <= 0:
            continue
        name = norm(str(record.get("name", "")))
        if not name:
            continue
        if name in found:
            raise SetupError(
                f"Nome de playlist duplicado na estação {STATION_ID}: "
                f"{record.get('name')}. Abortando para não escolher um ID ambíguo."
            )
        found[name] = record

    if not found:
        raise SetupError(
            f"A API retornou inventário vazio/sem IDs válidos para a estação "
            f"{STATION_ID}. Confira a resposta de GET /api/station/2/playlists; "
            "nenhuma alteração foi feita."
        )
    return found

def resolve_id(ref: str, refs: dict[str, dict[str, Any]], live: dict[str, dict[str, Any]]) -> int:
    if ref not in refs:
        raise SetupError(f"Referência ausente no export: {ref}")
    name = norm(refs[ref]["name"])
    record = live.get(name)
    if not record:
        raise SetupError(f"Não consegui confirmar o ID em produção para '{refs[ref]['name']}'.")
    return int(record["id"])

def group_payload(name: str, group_type: str, schedule: list[dict[str, Any]], play_per_songs: int = 0, merge: bool = False) -> dict[str, Any]:
    return {
        "name":name, "description":"Grupo nativo AutoDJ gerado para a programação Gospel Hits.",
        "source":"playlists", "type":group_type, "order":"sequential", "weight":3,
        "is_enabled":True, "is_jingle":False, "avoid_duplicates":False,
        "include_in_requests":False, "include_in_on_demand":False,
        "play_per_songs":play_per_songs, "play_per_minutes":0,
        "play_per_hour_minute":0, "backend_options":["merge"] if merge else [],
        "schedule_items":schedule,
    }

def verify_protected_playlists(live: dict[str, dict[str, Any]]) -> None:
    rotation = live.get(norm("ROTAÇÃO GERAL"))
    institutional = live.get(norm("BLOCO COMERCIAL"))
    if not rotation or int(rotation.get("id", -1)) != 85 or rotation.get("source") != "songs":
        raise SetupError("A playlist protegida 85 não corresponde à ROTAÇÃO GERAL; abortando.")
    if (
        not institutional
        or int(institutional.get("id", -1)) != 147
        or institutional.get("source") != "playlists"
        or institutional.get("type") != "once_per_x_songs"
        or int(institutional.get("play_per_songs", 0)) != 6
        or "merge" not in (institutional.get("backend_options") or [])
    ):
        raise SetupError("O grupo protegido 147 não corresponde ao BLOCO COMERCIAL a cada 6 músicas; abortando.")


def build_plan(dump: dict[str, Any], live: dict[str, dict[str, Any]]) -> dict[str, Any]:
    refs = playlist_ref_map(dump)
    ids = {key:resolve_id(ref,refs,live) for key,ref in SHARED.items()}

    # The bridge must be a child of a wrapper scheduled exactly like playlist 85.
    # Refuse to proceed if the live rotation schedule has not been configured.
    rotation_live = live.get(norm(ROTATION_NAME))
    bridge_live = live.get(norm(ROTATION_BRIDGE_NAME))
    if (
        not rotation_live or int(rotation_live.get("id", -1)) != 85
        or rotation_live.get("source") != "songs"
    ):
        raise SetupError("ROTAÇÃO GERAL 85 não foi confirmada no inventário ao vivo.")
    if not bridge_live or bridge_live.get("source") != "songs":
        raise SetupError("VINHETAS PONTES (ROTAÇÃO GERAL) não foi confirmada como playlist musical.")
    rotation_schedule = list(rotation_live.get("schedule_items") or [])
    if not rotation_schedule:
        raise SetupError(
            "A playlist ROTAÇÃO GERAL 85 está sem schedule_items na API. "
            "Aplique primeiro a configuração nativa da rotação; nenhuma alteração foi feita."
        )
    rotation_bridge_id = int(bridge_live["id"])
    rotation_group = {
        "key": ROTATION_GROUP_KEY,
        "name": ROTATION_GROUP_NAME,
        "updates": {
            rotation_bridge_id: {
                "type": "default",
                "play_per_songs": 0,
                "schedule_items": [],
            }
        },
        "payload": group_payload(
            ROTATION_GROUP_NAME, "default", make_schedule(rotation_schedule, "show")
        ),
        "members": [
            member(85, 1),
            member(rotation_bridge_id, 2),
        ],
    }

    plans = []
    skipped = []
    for show in SHOWS:
        music = refs.get(show["music"])
        if not music or not music.get("media"):
            skipped.append(f'{show["name"]}: playlist musical vazia/ausente')
            continue
        source_schedule = schedules_from_export(music)
        if not source_schedule:
            raise SetupError(f'{show["name"]}: não há grade de horários no export.')
        required = [show["music"],show["bridge"],show["opening"],show["notice"],show["closing"]]
        for optional in (show["break"],show["return"]):
            if optional:
                required.append(optional)
        for ref in required:
            if ref not in refs:
                raise SetupError(f'{show["name"]}: playlist ausente no export: {ref}')
        music_id = resolve_id(show["music"],refs,live)
        bridge_id = resolve_id(show["bridge"],refs,live)
        opening_id = resolve_id(show["opening"],refs,live)
        notice_id = resolve_id(show["notice"],refs,live)
        closing_id = resolve_id(show["closing"],refs,live)
        break_id = resolve_id(show["break"],refs,live) if show["break"] else ids["entry"]
        return_id = resolve_id(show["return"],refs,live) if show["return"] else ids["exit"]
        plans.append({
            "show":show, "schedule":source_schedule,
            "updates":{
                music_id:{"type":"default","source":"songs"},
                bridge_id:{"type":"default","play_per_songs":0},
                break_id:{"type":"default"},
                return_id:{"type":"default"},
                opening_id:{"type":"once_per_hour","play_per_hour_minute":source_schedule[0]["start_time"]%100,"schedule_items":make_schedule(source_schedule,"opening")},
                notice_id:{"type":"default"},
                closing_id:{"type":"once_per_hour","play_per_hour_minute":shift_time(source_schedule[0]["end_time"],-2)%100,"schedule_items":make_schedule(source_schedule,"closing")},
            },
            "groups":[
                {"key":"main","name":f'GH AUTO - {show["name"]}',
                 "payload":group_payload(f'GH AUTO - {show["name"]}',"default",make_schedule(source_schedule,"show")),
                 "members":[member(music_id,1),member(bridge_id,2)]},
                {"key":"pre","name":f'GH AVISO - {show["name"]}',
                 "payload":group_payload(f'GH AVISO - {show["name"]}',"default",make_schedule(source_schedule,"pre")),
                 "members":[member(break_id,1),member(ids["institutional"],2),member(notice_id,3),member(return_id,4)]},
            ],
        })
    return {"plans":plans,"skipped":skipped,"shared_ids":ids,"rotation_group":rotation_group}

def main() -> int:
    parser=argparse.ArgumentParser(description="Configura grupos nativos dos especiais Gospel Hits.")
    parser.add_argument("--export",default="station_2_playlists.json")
    parser.add_argument("--apply",action="store_true",help="Grava alterações; sem esta opção é dry-run.")
    parser.add_argument("--state-file",default=STATE_DEFAULT)
    parser.add_argument("--backup-dir",default=".")
    args=parser.parse_args()
    base=os.environ.get("AZURACAST_URL","").strip()
    key=os.environ.get("AZURACAST_API_KEY","").strip()
    if not base or not key:
        print("Defina AZURACAST_URL e AZURACAST_API_KEY.",file=sys.stderr); return 2
    try:
        dump=json.loads(Path(args.export).read_text(encoding="utf-8"))
        if dump.get("station",{}).get("name","").strip().upper()!="GOSPEL HITS":
            raise SetupError("O export não pertence à estação GOSPEL HITS.")
        api=Api(base,key)
        live=resolve_live_ids(api)
        verify_protected_playlists(live)
        # Fetch the full playlist record: the inventory endpoint may omit schedules.
        live[norm(ROTATION_NAME)] = api.get_playlist(85)
        plan=build_plan(dump,live)
        print("PRÉ-VALIDAÇÃO DOS ESPECIAIS")
        print(f"Estação: {STATION_ID} — GOSPEL HITS")
        print("Programas com playlists musicais: "+", ".join(p["show"]["name"] for p in plan["plans"]))
        for warning in plan["skipped"]: print("IGNORADO: "+warning)
        print("Cada grupo principal alterna música e VHT própria após cada faixa.")
        print("O aviso pré-programa é: break -> institucional -> aviso -> retorno, em uma única passagem.")
        print("O grupo institucional existente 147 permanece independente e inalterado (a cada 6 músicas).")
        print(
            f"{ROTATION_GROUP_NAME}: membros 85 (música) e {plan['rotation_group']['members'][1]['id']} (vinhetas), "
            "com a mesma grade da Rotação Geral."
        )
        print("A playlist de pontes deixa de ser candidata global e só toca dentro do grupo da rotação.")
        print("A playlist 85, o grupo comercial 147, estação 1 e Liquidsoap não terão suas configurações alteradas.")
        if not args.apply:
            print("DRY-RUN: nenhuma alteração foi gravada."); return 0

        state_path=Path(args.state_file).expanduser()
        state=json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"station_id":STATION_ID,"groups":{}}
        if state.get("station_id")!=STATION_ID: raise SetupError("Arquivo de estado pertence a outra estação.")
        backup={"created_at":datetime.now(timezone.utc).isoformat(),"station_id":STATION_ID,"playlists":{},"existing_groups":{},"created_groups":[]}
        modified=[]
        created=[]
        try:
            # Back up all existing playlists and previously created groups before writes.
            update_ids={pid for p in plan["plans"] for pid in p["updates"]}
            update_ids.update(plan["rotation_group"]["updates"])
            for pid in sorted(update_ids):
                record=api.get_playlist(pid)
                backup["playlists"][str(pid)]={k:record.get(k) for k in ("name","source","type","play_per_songs","play_per_hour_minute","schedule_items")}
            rotation_existing_id=state["groups"].get(ROTATION_GROUP_KEY)
            if rotation_existing_id:
                record=api.get_playlist(int(rotation_existing_id))
                if record.get("name")!=ROTATION_GROUP_NAME or record.get("source")!="playlists":
                    raise SetupError("Grupo salvo no estado não confere: GH AUTO - ROTAÇÃO GERAL.")
                backup["existing_groups"][str(rotation_existing_id)]=record
            for p in plan["plans"]:
                for g in p["groups"]:
                    state_key=p["show"]["key"]+":"+g["key"]
                    existing_id=state["groups"].get(state_key)
                    if existing_id:
                        record=api.get_playlist(int(existing_id))
                        if record.get("name")!=g["name"] or record.get("source")!="playlists":
                            raise SetupError(f"Grupo salvo no estado não confere: {g['name']}.")
                        backup["existing_groups"][str(existing_id)]=record
            backup_dir=Path(args.backup_dir).expanduser().resolve(); backup_dir.mkdir(parents=True,exist_ok=True)
            backup_path=backup_dir/(BACKUP_PREFIX+datetime.now().strftime("%Y%m%d-%H%M%S")+".json")
            backup_path.write_text(json.dumps(backup,ensure_ascii=False,indent=2),encoding="utf-8")
            print(f"Backup: {backup_path}")

            for pid,payload in plan["rotation_group"]["updates"].items():
                modified.append(pid); api.update(pid,payload)
            rotation_existing_id=state["groups"].get(ROTATION_GROUP_KEY)
            if rotation_existing_id:
                rotation_group_id=int(rotation_existing_id)
                api.update(rotation_group_id,plan["rotation_group"]["payload"])
            else:
                record=api.create(plan["rotation_group"]["payload"])
                rotation_group_id=int(record["id"])
                created.append(rotation_group_id)
                backup["created_groups"].append(rotation_group_id)
                state["groups"][ROTATION_GROUP_KEY]=rotation_group_id
                state_path.parent.mkdir(parents=True,exist_ok=True)
                state_path.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
                backup_path.write_text(json.dumps(backup,ensure_ascii=False,indent=2),encoding="utf-8")
            api.members(rotation_group_id,plan["rotation_group"]["members"])

            for p in plan["plans"]:
                for pid,payload in p["updates"].items():
                    modified.append(pid); api.update(pid,payload)
                group_ids={}
                for g in p["groups"]:
                    state_key=p["show"]["key"]+":"+g["key"]
                    existing_id=state["groups"].get(state_key)
                    if existing_id:
                        record=api.get_playlist(int(existing_id))
                        if record.get("name")!=g["name"] or record.get("source")!="playlists":
                            raise SetupError(f"Grupo salvo no estado não confere: {g['name']}.")
                        group_id=int(existing_id)
                        api.update(group_id,g["payload"])
                    else:
                        record=api.create(g["payload"]); group_id=int(record["id"])
                        created.append(group_id); backup["created_groups"].append(group_id)
                        state["groups"][state_key]=group_id
                        state_path.parent.mkdir(parents=True,exist_ok=True)
                        state_path.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
                        backup_path.write_text(json.dumps(backup,ensure_ascii=False,indent=2),encoding="utf-8")
                    group_ids[g["key"]]=group_id
                for g in p["groups"]:
                    resolved=[]
                    for item in g["members"]:
                        if "ref_group" in item:
                            resolved.append(member(group_ids[item["ref_group"]],int(item["weight"])))
                        else:
                            resolved.append(item)
                    api.members(group_ids[g["key"]],resolved)
            print("SUCESSO: grupos da rotação geral e dos especiais criados/configurados.")
            print("Top Hits foi ignorado porque a playlist musical veio vazia no export.")
            print("Aplicado somente à estação 2. Playlist 85 e grupo 147 preservados; ponte da rotação vinculada exclusivamente ao grupo programado. Liquidsoap não foi alterado.")
            return 0
        except Exception as original:
            rollback=[]
            for pid in reversed(modified):
                old=backup["playlists"].get(str(pid),{})
                try: api.update(pid,{k:old[k] for k in ("source","type","play_per_songs","play_per_hour_minute","schedule_items") if k in old})
                except Exception as exc: rollback.append(f"playlist {pid}: {exc}")
            for gid, old in backup["existing_groups"].items():
                try:
                    api.update(int(gid), {k:old[k] for k in ("type","play_per_songs","play_per_minutes","play_per_hour_minute","backend_options","schedule_items") if k in old})
                    old_members = [
                        {
                            "id":int(m["id"]),
                            "weight":int(m.get("weight",1)),
                            "consecutive_plays":int(m.get("consecutive_plays",0)),
                            "play_full_cycle":bool(m.get("play_full_cycle",False)),
                            "allowed_requests":m.get("allowed_requests","none"),
                        }
                        for m in old.get("playlists",[])
                    ]
                    api.members(int(gid), old_members)
                except Exception as exc: rollback.append(f"grupo existente {gid}: {exc}")
            for gid in reversed(created):
                try: api.delete(gid)
                except Exception as exc: rollback.append(f"grupo {gid}: {exc}")
            for key, value in list(state["groups"].items()):
                if int(value) in created:
                    del state["groups"][key]
            state_path.parent.mkdir(parents=True,exist_ok=True)
            state_path.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
            if rollback:
                raise SetupError(f"Falha: {original}. Rollback incompleto: {'; '.join(rollback)}. Backup: {backup_path}")
            raise SetupError(f"Falha; alterações anteriores restauradas. Motivo: {original}. Backup: {backup_path}")
    except (OSError,ValueError,KeyError,SetupError,HTTPError) as exc:
        print(f"ERRO: {exc}",file=sys.stderr); return 1

if __name__=="__main__":
    raise SystemExit(main())
