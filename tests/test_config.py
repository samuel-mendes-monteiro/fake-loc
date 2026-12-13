import os
import pwd
from pathlib import Path
from types import SimpleNamespace

from fakeloc.config import ConfigStore, real_home
from fakeloc.models import DeviceInfo, FakeLocError, Location, State, Status


def test_real_home_uses_sudo_user(monkeypatch):
    fake = SimpleNamespace(pw_dir="/Users/samuel")
    monkeypatch.setattr(pwd, "getpwnam", lambda n: fake if n == "samuel" else None)
    assert real_home({"SUDO_USER": "samuel"}) == Path("/Users/samuel")


def test_real_home_without_sudo():
    assert real_home({}) == Path.home()


def test_missing_file_gives_defaults(tmp_path):
    cfg = ConfigStore(tmp_path / "c.json", owner=None).load()
    assert cfg.port == 8000 and cfg.favorites == [] and cfg.pinned_udid is None


def test_favorites_roundtrip(tmp_path):
    s = ConfigStore(tmp_path / "c.json", owner=None)
    fav = s.add_favorite("Casa", -15.79, -47.88)
    s.rename_favorite(fav.id, "Minha casa")
    assert [f.name for f in ConfigStore(tmp_path / "c.json", owner=None).load().favorites] == ["Minha casa"]
    s.remove_favorite(fav.id)
    assert s.load().favorites == []


def test_corrupt_json_is_backed_up(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{nope")
    assert ConfigStore(p, owner=None).load().favorites == []
    assert (tmp_path / "c.json.bak").read_text() == "{nope"


def test_save_chowns_file_and_dir(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(os, "chown", lambda p, u, g: calls.append((Path(p).name, u, g)))
    ConfigStore(tmp_path / "d" / "c.json", owner=(501, 20)).add_favorite("UnB", -15.76, -47.87)
    assert ("d", 501, 20) in calls and ("c.json", 501, 20) in calls


def test_last_applied_roundtrip(tmp_path):
    s = ConfigStore(tmp_path / "c.json", owner=None)
    s.set_last_applied(Location(-15.0, -47.0))
    assert s.load().last_applied == Location(-15.0, -47.0)


def test_status_to_json():
    dev = DeviceInfo("U1", "iPhone de Samuel", "iPhone 14 Pro", "27.2.1")
    st = Status(
        state=State.ERRO,
        device=dev,
        location=None,
        error=FakeLocError("DEV_MODE_OFF", "Ative...", "reveal_developer_mode"),
        candidates=[dev],
        last_applied=Location(1.0, 2.0),
    )
    j = st.to_json()
    assert j["state"] == "erro"
    assert j["device"] == {"udid": "U1", "name": "iPhone de Samuel", "model": "iPhone 14 Pro", "ios_version": "27.2.1"}
    assert j["error"] == {"code": "DEV_MODE_OFF", "message": "Ative...", "action": "reveal_developer_mode"}
    assert j["location"] is None and j["last_applied"] == {"lat": 1.0, "lon": 2.0}
    assert len(j["candidates"]) == 1


def test_migrates_config_from_old_locsim_folder(tmp_path):
    # O projeto se chamava locsim: favoritos salvos em ~/.locsim continuam valendo.
    old = tmp_path / ".locsim" / "config.json"
    old.parent.mkdir()
    old.write_text('{"favorites": [{"id": "a1", "name": "Casa", "lat": 1.0, "lon": 2.0}], "port": 8000}')
    new = tmp_path / ".fakeloc" / "config.json"
    store = ConfigStore(new, None, legacy_path=old)
    cfg = store.load()
    assert [f.name for f in cfg.favorites] == ["Casa"]
    assert new.exists()  # copiado para o lugar novo
    assert old.exists()  # o antigo fica intacto


def test_new_config_wins_over_old(tmp_path):
    old = tmp_path / ".locsim" / "config.json"
    old.parent.mkdir()
    old.write_text('{"favorites": [{"id": "a1", "name": "Velho", "lat": 1.0, "lon": 2.0}]}')
    new = tmp_path / ".fakeloc" / "config.json"
    new.parent.mkdir()
    new.write_text('{"favorites": []}')
    assert ConfigStore(new, None, legacy_path=old).load().favorites == []
