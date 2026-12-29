"""The stack has a consumer for every queue that a message without a card can reach."""

from __future__ import annotations

from pathlib import Path
from typing import Any, get_args

import yaml

from opensoundroom.queue import DOWNLOAD_QUEUE, QueueName
from opensoundroom.workers.app import UPKEEP_QUEUE

ROOT = Path(__file__).resolve().parents[2]


def workers() -> dict[str, dict[str, Any]]:
    """The services of the compose file that run a Celery worker."""
    services = yaml.safe_load((ROOT / "docker-compose.yaml").read_text())["services"]
    return {
        name: service
        for name, service in services.items()
        if service.get("command", [])[:1] == ["celery"]
    }


def queues(service: dict[str, Any]) -> list[str]:
    command: list[str] = service["command"]
    return command[command.index("-Q") + 1].split(",")


def test_every_queue_that_needs_no_card_has_a_worker() -> None:
    wanted = {name for name in get_args(QueueName) if not name.startswith("gpu.")}
    consumed = {queue for service in workers().values() for queue in queues(service)}

    assert consumed >= wanted | {DOWNLOAD_QUEUE, UPKEEP_QUEUE}


def test_one_worker_schedules_the_sweep_and_runs_it() -> None:
    scheduling = [service for service in workers().values() if "-B" in service["command"]]

    assert len(scheduling) == 1
    assert UPKEEP_QUEUE in queues(scheduling[0])
    # The image is read-only, and the schedule file needs a place to be written.
    command = scheduling[0]["command"]
    assert command[command.index("-s") + 1].startswith("/tmp/")


def test_no_worker_keeps_the_health_check_of_the_api() -> None:
    """The image's check asks the API's port, which no worker listens on."""
    for name, service in workers().items():
        assert "inspect ping" in service["healthcheck"]["test"][1], name


def stack() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load((ROOT / "docker-compose.yaml").read_text())
    return loaded


def test_every_model_queue_has_a_worker_with_a_card() -> None:
    wanted = {"gpu.music", "gpu.effects"}
    by_queue = {queue: service for service in workers().values() for queue in queues(service)}

    assert wanted <= set(by_queue)
    for queue in wanted:
        service = by_queue[queue]
        assert service["profiles"] == ["gpu"], "a server without a card starts without them"
        devices = service["deploy"]["resources"]["reservations"]["devices"]
        assert devices[0]["capabilities"] == ["gpu", "utility"]


def test_no_model_worker_reaches_the_internet_or_writes_the_models() -> None:
    compose = stack()
    assert compose["networks"]["backend"]["internal"] is True
    for name in ("worker-music", "worker-effects"):
        service = compose["services"][name]
        assert service["networks"] == ["backend"], name
        store = [v for v in service["volumes"] if isinstance(v, dict) and v["target"] == "/models"]
        assert store[0]["read_only"] is True, name
        assert service["read_only"] is True
    for name in ("postgres", "redis"):
        assert "backend" in compose["services"][name]["networks"], name


def test_the_lease_overlay_mounts_the_tool_read_only_into_the_model_workers() -> None:
    overlay = yaml.safe_load((ROOT / "compose/gpu-lease.yaml").read_text())["services"]

    assert set(overlay) == {"worker-music", "worker-effects"}
    for service in overlay.values():
        assert service["environment"]["GPU_LEASE_DIR"] == "/var/lib/gpu-lease"
        tool, state = service["volumes"]
        assert (tool["target"], tool["read_only"]) == ("/opt/gpu-lease", True)
        assert state["target"] == "/var/lib/gpu-lease"


def test_only_the_api_and_the_page_have_the_page_key() -> None:
    """A worker or anything else with it could approve a draft."""
    holders = {
        name
        for name, service in stack()["services"].items()
        if "page_token" in service.get("secrets", [])
    }

    assert holders == {"api", "web"}


def test_the_import_worker_has_the_image_with_ffmpeg() -> None:
    services = stack()["services"]

    assert services["worker-io"]["build"]["target"] == "io"
    assert services["worker-io"]["image"] != services["api"]["image"]
    assert services["api"]["build"]["target"] == "runtime"
    dockerfile = (ROOT / "docker/api/Dockerfile").read_text()
    assert "install -y --no-install-recommends ffmpeg" in dockerfile.split("AS io")[1]


def test_the_published_overlay_replaces_every_image_that_is_built_here() -> None:
    overlay = (ROOT / "compose/published.yaml").read_text()
    version = (ROOT / "VERSION").read_text().strip()
    # `!reset` is Compose's own tag.
    published = yaml.safe_load(overlay.replace("!reset null", "null"))["services"]
    services = stack()["services"]
    own = {name for name, service in services.items() if service["image"].endswith(":dev")}

    assert set(published) == own
    for name, service in published.items():
        built = services[name]["image"].removesuffix(":dev")
        expected = f"davidamacey/{built}:${{OPENSOUNDROOM_VERSION:-{version}}}"
        assert service["image"] == expected, name
        assert ("build" in service) == ("build" in services[name]), name
