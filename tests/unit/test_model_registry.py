"""The registry file, the store on disk and what the Models routes answer."""

from __future__ import annotations

from pathlib import Path

import pytest

from model_store import TEXT, Records, Store
from opensoundroom.errors import SoundError
from opensoundroom.registry import files
from opensoundroom.registry.catalogue import app_root, load_catalogue, read_catalogue


def test_every_entry_has_a_licence_text_and_pinned_revisions() -> None:
    catalogue = load_catalogue()

    assert [model.id for model in catalogue.models] == [
        "ace-step-1.5-xl-turbo",
        "moss-soundeffect-v2",
    ]
    assert all(len(model.licence_text) > 500 for model in catalogue.models)
    assert all(len(part.revision) == 40 for model in catalogue.models for part in model.parts)
    assert [name for model in catalogue.models for name in model.default_for] == [
        "music",
        "sound_effect",
    ]


def test_every_entry_has_a_card() -> None:
    cards = app_root() / "models/cards"

    assert all((cards / f"{model.id}.md").is_file() for model in load_catalogue().models)


@pytest.mark.parametrize("bad", ["../out", "/etc/passwd", "a/../../b"])
def test_a_path_that_leaves_the_store_is_refused(tmp_path: Path, bad: str) -> None:
    Store(tmp_path, path=bad)

    with pytest.raises(ValueError, match="plain relative path"):
        read_catalogue(tmp_path)


def test_a_part_without_its_marker_is_not_installed(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.put_files()

    assert not files.installed(store.models, store.model)


def test_a_verified_part_is_installed_and_readable_by_sha256sum(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.put_files()

    assert files.verify(store.models, store.part) == []
    assert files.installed(store.models, store.model)
    first = files.marker(store.models, store.part).read_text().splitlines()[0]
    assert (
        first == f"{store.part.files[0].sha256}  {store.part.revision}/{store.part.files[0].path}"
    )


async def test_a_wrong_hash_is_not_usable_and_the_file_is_fetched_again(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.put_files()
    wrong = files.folder(store.models, store.part) / "weights.bin"
    wrong.write_bytes(b"x" * wrong.stat().st_size)

    assert files.verify(store.models, store.part) == ["weights.bin"]
    assert not wrong.exists()
    assert not files.installed(store.models, store.model)


async def test_the_feed_says_what_is_downloaded_without_a_database(tmp_path: Path) -> None:
    store = Store(tmp_path)
    service = store.service(records=None)

    before = (await service.feed()).models[0]
    store.put_files()
    files.verify(store.models, store.part)
    after = (await service.feed()).models[0]

    assert (before.available, before.reason) == (False, "not downloaded")
    assert (after.available, after.reason) == (True, None)


async def test_a_changed_licence_text_asks_again(tmp_path: Path) -> None:
    store = Store(tmp_path)
    records = Records()
    read = await store.service(records).licence("tiny")
    await store.service(records).accept("tiny", read.text_sha256)
    store.write_licence(TEXT + "New terms.\n")

    changed = store.service(records)
    listed = (await changed.list()).models[0]
    with pytest.raises(SoundError) as refused:
        await changed.download("tiny")
    with pytest.raises(SoundError) as stale:
        await changed.accept("tiny", read.text_sha256)

    assert listed.licence.accepted_at is None
    assert refused.value.code == "licence_not_accepted"
    assert stale.value.code == "licence_changed"
    assert records.sent == []


async def test_a_download_is_queued_once(tmp_path: Path) -> None:
    store = Store(tmp_path)
    records = Records()
    service = store.service(records)
    await service.accept("tiny", store.model.licence_sha256)

    first = await service.download("tiny")
    with pytest.raises(SoundError) as second:
        await service.download("tiny")

    assert (first.state, first.bytes_total) == ("queued", store.model.bytes)
    assert second.value.code == "download_running"
    assert records.sent == ["tiny"]


async def test_a_download_that_cannot_be_queued_does_not_stay_open(tmp_path: Path) -> None:
    store = Store(tmp_path)
    records = Records(queue_down=True)
    service = store.service(records)
    await service.accept("tiny", store.model.licence_sha256)

    with pytest.raises(ConnectionError):
        await service.download("tiny")

    assert records.latest is not None
    assert records.latest.state == "failed"


async def test_too_little_space_is_refused_before_anything_is_queued(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path)
    records = Records()
    service = store.service(records)
    await service.accept("tiny", store.model.licence_sha256)
    monkeypatch.setattr(files, "free_bytes", lambda _root: 1000)

    with pytest.raises(SoundError) as refused:
        await service.download("tiny")

    assert (refused.value.status, refused.value.code) == (507, "no_space")
    assert records.sent == []
    assert records.latest is None
