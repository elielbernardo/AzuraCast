#!/usr/bin/env python3
"""
Configure the Gospel Hits general rotation with the native AzuraCast AutoDJ.

This script changes only station 2 playlists 85 (general rotation) and 147
(existing institutional block group). It does not create or delete playlists,
does not edit station 1, and does not call or modify Liquidsoap configuration.

Dry-run is the default. Pass --apply to write changes.
Required environment:
  AZURACAST_URL=https://your-azuracast-host
  AZURACAST_API_KEY=your-api-key
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

STATION_ID = 2
ROTATION_PLAYLIST_ID = 85
COMMERCIAL_GROUP_ID = 147
EXPECTED_GROUP_MEMBERS = [169, 168, 172, 170, 168, 170, 168, 149]

# ISO-8601 weekdays: Monday=1 ... Sunday=7.
# General rotation only; all special-program windows are intentionally excluded.
ROTATION_WINDOWS = [
    {"days": [1, 2, 3, 4, 5], "start_time": 0, "end_time": 1200},
    {"days": [1, 2, 3, 4, 5], "start_time": 1800, "end_time": 2100},
    {"days": [6], "start_time": 0, "end_time": 1000},
    {"days": [6], "start_time": 1100, "end_time": 1200},
    {"days": [7], "start_time": 0, "end_time": 1200},
    # AzuraCast treats end_time < start_time as an overnight interval.
    {"days": [7], "start_time": 1300, "end_time": 0},
]


class ApiError(RuntimeError):
    pass


class AzuraCastApi:
    def __init__(self, base_url: str, api_key: str) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ApiError("AZURACAST_URL precisa ser uma URL HTTP(S) válida.")
        self.base_url = base_url.rstrip("/")
        if self.base_url.endswith("/api"):
            self.base_url = self.base_url[:-4]
        self.api_key = api_key

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}/api{path}"
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            url,
            data=body,
            method=method,
            headers={
                "X-API-Key": self.api_key,
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "GospelHits-Native-AutoDJ-Setup/1.0",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            if exc.code == 403 and "NotLoggedInException" in details:
                raise ApiError(
                    f"{method} {path}: HTTP 403 (API não autenticada). "
                    "Confira se AZURACAST_API_KEY contém uma chave criada em "
                    "'Meu Perfil > Minhas Chaves de API' e se ela pertence a um "
                    "usuário com acesso à estação 2. O script envia a chave nos "
                    "cabeçalhos X-API-Key e Authorization: Bearer. "
                    "Nenhuma alteração foi feita."
                ) from exc
            raise ApiError(f"{method} {path}: HTTP {exc.code}: {details}") from exc
        except URLError as exc:
            raise ApiError(f"Falha de conexão com AzuraCast: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ApiError(f"Resposta não é JSON válido em {method} {path}.") from exc

    def playlist(self, playlist_id: int) -> dict[str, Any]:
        result = self.request(
            "GET", f"/station/{STATION_ID}/playlist/{playlist_id}"
        )
        if not isinstance(result, dict):
            raise ApiError(f"Resposta inesperada ao consultar playlist {playlist_id}.")
        return result

    def update_playlist(self, playlist_id: int, payload: dict[str, Any]) -> None:
        self.request(
            "PUT",
            f"/station/{STATION_ID}/playlist/{playlist_id}",
            payload,
        )


def schedule_items(for_group: bool) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for window in ROTATION_WINDOWS:
        items.append(
            {
                "start_time": window["start_time"],
                "end_time": window["end_time"],
                "start_date": None,
                "end_date": None,
                "days": list(window["days"]),
                "loop_once": False,
                "prevent_requests": False,
                "reset_queue_at_start": for_group,
                "reset_queue_recursive": for_group,
            }
        )
    return items


def ordered_member_ids(group: dict[str, Any]) -> list[int]:
    members = group.get("playlists")
    if not isinstance(members, list):
        raise ApiError(
            "A API não retornou os integrantes do grupo 147 em 'playlists'; "
            "nenhuma alteração foi feita."
        )
    try:
        ordered = sorted(members, key=lambda item: int(item.get("weight", 0)))
        return [int(item["id"]) for item in ordered]
    except (TypeError, KeyError, ValueError) as exc:
        raise ApiError("Não foi possível validar a ordem dos integrantes do grupo 147.") from exc


def verify_station_playlist(record: dict[str, Any], playlist_id: int, expected_source: str) -> None:
    if int(record.get("id", -1)) != playlist_id:
        raise ApiError(f"A API retornou um ID inesperado para a playlist {playlist_id}.")
    if int(record.get("station_id", -1)) != STATION_ID:
        raise ApiError(
            f"Playlist {playlist_id} não pertence à estação {STATION_ID}; "
            "nenhuma alteração foi feita."
        )
    if record.get("source") != expected_source:
        raise ApiError(
            f"Playlist {playlist_id} deveria ter source='{expected_source}', "
            f"mas a API retornou '{record.get('source')}'. "
            "Nenhuma playlist será convertida automaticamente."
        )
    if not record.get("is_enabled", False):
        raise ApiError(f"Playlist {playlist_id} está desativada. Nenhuma alteração foi feita.")


def normalize_schedule(items: Any) -> list[tuple[int, int, tuple[int, ...]]]:
    if not isinstance(items, list):
        return []
    normalized = []
    for item in items:
        normalized.append(
            (
                int(item["start_time"]),
                int(item["end_time"]),
                tuple(sorted(int(day) for day in item.get("days", []))),
            )
        )
    return sorted(normalized)


def target_schedule() -> list[tuple[int, int, tuple[int, ...]]]:
    return sorted(
        (
            int(item["start_time"]),
            int(item["end_time"]),
            tuple(sorted(item["days"])),
        )
        for item in ROTATION_WINDOWS
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Configura somente a Rotação Geral e o grupo institucional 147 via AutoDJ nativo."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Grava as alterações. Sem esta opção, executa somente a validação (dry-run).",
    )
    parser.add_argument(
        "--backup-dir",
        default=".",
        help="Pasta para salvar o backup JSON antes das alterações (padrão: diretório atual).",
    )
    args = parser.parse_args()

    base_url = os.environ.get("AZURACAST_URL", "").strip()
    api_key = os.environ.get("AZURACAST_API_KEY", "").strip()
    if not base_url or not api_key:
        print(
            "Defina AZURACAST_URL e AZURACAST_API_KEY antes de executar.",
            file=sys.stderr,
        )
        return 2

    api = AzuraCastApi(base_url, api_key)

    try:
        rotation = api.playlist(ROTATION_PLAYLIST_ID)
        group = api.playlist(COMMERCIAL_GROUP_ID)

        verify_station_playlist(rotation, ROTATION_PLAYLIST_ID, "songs")
        verify_station_playlist(group, COMMERCIAL_GROUP_ID, "playlists")

        actual_members = ordered_member_ids(group)
        if actual_members != EXPECTED_GROUP_MEMBERS:
            raise ApiError(
                "Os integrantes atuais do grupo 147 não correspondem à sequência "
                f"confirmada. Atual: {actual_members}; esperado: {EXPECTED_GROUP_MEMBERS}. "
                "O script não vai sobrescrever nem reorganizar integrantes."
            )

        if rotation.get("type") not in ("default", None):
            print(
                f"Atenção: Rotação Geral 85 está com type='{rotation.get('type')}'. "
                "O script manterá esse valor."
            )

        rotation_payload = {"schedule_items": schedule_items(for_group=False)}
        group_payload = {
            "type": "once_per_x_songs",
            "play_per_songs": 6,
            "order": "sequential",
            "schedule_items": schedule_items(for_group=True),
        }

        backup = {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "station_id": STATION_ID,
            "note": "Backup anterior à configuração nativa do AutoDJ; somente playlists 85 e 147.",
            "rotation_85": rotation,
            "commercial_group_147": group,
            "planned_changes": {
                "rotation_85": rotation_payload,
                "commercial_group_147": group_payload,
            },
        }

        print("PRÉ-VALIDAÇÃO CONCLUÍDA")
        print(f"Estação: {STATION_ID} (Gospel Hits)")
        print(f"Rotação Geral: {ROTATION_PLAYLIST_ID} — {rotation.get('name')}")
        print(f"Grupo institucional: {COMMERCIAL_GROUP_ID} — {group.get('name')}")
        print(f"Integrantes preservados: {actual_members}")
        print("Regra do grupo: a cada 6 músicas, ordem sequencial.")
        print("Janelas da Rotação Geral:")
        for item in ROTATION_WINDOWS:
            days = ",".join(str(day) for day in item["days"])
            print(
                f"  dias ISO [{days}]: {item['start_time']:04d}–{item['end_time']:04d}"
            )

        if not args.apply:
            print("\nDRY-RUN: nenhuma alteração foi gravada.")
            print("Revise os dados acima e execute novamente com --apply para aplicar.")
            return 0

        backup_dir = Path(args.backup_dir).expanduser().resolve()
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / (
            "backup-gospelhits-native-autodj-"
            + datetime.now().strftime("%Y%m%d-%H%M%S")
            + ".json"
        )
        backup_path.write_text(
            json.dumps(backup, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\nBackup salvo antes das alterações: {backup_path}")

        # Only update the two explicitly approved playlists.
        # Existing group membership is intentionally not rewritten.
        # If either write or the read-after-write validation fails, restore both
        # playlists from the snapshot saved above.
        attempted_writes: list[int] = []
        try:
            attempted_writes.append(ROTATION_PLAYLIST_ID)
            api.update_playlist(ROTATION_PLAYLIST_ID, rotation_payload)

            attempted_writes.append(COMMERCIAL_GROUP_ID)
            api.update_playlist(COMMERCIAL_GROUP_ID, group_payload)

            rotation_after = api.playlist(ROTATION_PLAYLIST_ID)
            group_after = api.playlist(COMMERCIAL_GROUP_ID)

            if normalize_schedule(rotation_after.get("schedule_items")) != target_schedule():
                raise ApiError("A verificação posterior falhou para os horários da Rotação Geral 85.")
            if normalize_schedule(group_after.get("schedule_items")) != target_schedule():
                raise ApiError("A verificação posterior falhou para os horários do grupo 147.")
            if group_after.get("type") != "once_per_x_songs":
                raise ApiError("A verificação posterior falhou: tipo do grupo 147.")
            if int(group_after.get("play_per_songs", 0)) != 6:
                raise ApiError("A verificação posterior falhou: intervalo de seis músicas.")
            if group_after.get("order") != "sequential":
                raise ApiError("A verificação posterior falhou: ordem sequencial.")
            if ordered_member_ids(group_after) != EXPECTED_GROUP_MEMBERS:
                raise ApiError("A verificação posterior detectou alteração inesperada nos integrantes.")
        except Exception as original_error:
            rollback_errors = []
            if COMMERCIAL_GROUP_ID in attempted_writes:
                try:
                    api.update_playlist(
                        COMMERCIAL_GROUP_ID,
                        {
                            "type": group.get("type", "default"),
                            "play_per_songs": int(group.get("play_per_songs", 0)),
                            "order": group.get("order", "shuffle"),
                            "schedule_items": group.get("schedule_items", []),
                        },
                    )
                except Exception as rollback_error:
                    rollback_errors.append(f"grupo 147: {rollback_error}")
            if ROTATION_PLAYLIST_ID in attempted_writes:
                try:
                    api.update_playlist(
                        ROTATION_PLAYLIST_ID,
                        {"schedule_items": rotation.get("schedule_items", [])},
                    )
                except Exception as rollback_error:
                    rollback_errors.append(f"Rotação Geral 85: {rollback_error}")
            if rollback_errors:
                raise ApiError(
                    f"Falha na implementação: {original_error}. "
                    f"Também houve falha ao restaurar: {'; '.join(rollback_errors)}. "
                    f"Use o backup JSON: {backup_path}"
                ) from original_error
            raise ApiError(
                f"Falha na implementação; os dados anteriores foram restaurados via API. "
                f"Motivo original: {original_error}. Backup: {backup_path}"
            ) from original_error

        print("\nSUCESSO: Rotação Geral 85 e grupo 147 configurados e conferidos pela API.")
        print("Nenhuma playlist foi criada ou excluída.")
        print("Nenhum dado da estação 1 foi consultado ou alterado.")
        print("Nenhuma configuração Liquidsoap foi modificada.")
        return 0

    except (ApiError, OSError, ValueError, KeyError) as exc:
        print(f"\nERRO: {exc}", file=sys.stderr)
        print(
            "Interrompido. Confira o backup e o estado das duas playlists antes de tentar novamente.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
