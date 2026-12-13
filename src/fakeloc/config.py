"""Configuração e favoritos em ~/.fakeloc/config.json (antes ~/.locsim) do usuário real (mesmo rodando com sudo)."""

import json
import logging
import os
import pwd
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from fakeloc.models import Favorite, Location

logger = logging.getLogger(__name__)


def real_home(env: Mapping[str, str] = os.environ) -> Path:
    """Home do usuário que chamou o sudo; sem sudo, a home atual."""
    sudo_user = env.get("SUDO_USER")
    if sudo_user:
        entry = pwd.getpwnam(sudo_user)
        if entry is not None:
            return Path(entry.pw_dir)
    return Path.home()


@dataclass
class Config:
    pinned_udid: str | None = None
    port: int = 8000
    favorites: list[Favorite] = field(default_factory=list)
    last_applied: Location | None = None


def _config_from_json(data: dict) -> Config:
    last = data.get("last_applied")
    return Config(
        pinned_udid=data.get("pinned_udid"),
        port=int(data.get("port", 8000)),
        favorites=[Favorite(**f) for f in data.get("favorites", [])],
        last_applied=Location(**last) if last else None,
    )


class ConfigStore:
    def __init__(self, path: Path, owner: tuple[int, int] | None, legacy_path: Path | None = None) -> None:
        self.path = path
        self.owner = owner
        self.legacy_path = legacy_path  # config do tempo em que o projeto se chamava locsim

    @classmethod
    def for_current_user(cls) -> ConfigStore:
        owner = None
        sudo_user = os.environ.get("SUDO_USER")
        if sudo_user:
            entry = pwd.getpwnam(sudo_user)
            owner = (entry.pw_uid, entry.pw_gid)
        home = real_home()
        return cls(home / ".fakeloc" / "config.json", owner, legacy_path=home / ".locsim" / "config.json")

    def load(self) -> Config:
        if not self.path.exists() and self.legacy_path is not None and self.legacy_path.exists():
            logger.warning("copiando a configuração de %s para %s", self.legacy_path, self.path)
            self.save(ConfigStore(self.legacy_path, None).load())
        try:
            raw = self.path.read_text()
        except FileNotFoundError:
            return Config()
        try:
            return _config_from_json(json.loads(raw))
        except (ValueError, TypeError, KeyError) as exc:
            backup = self.path.with_name(self.path.name + ".bak")
            logger.warning("config.json inválido (%s); guardado em %s", exc, backup)
            os.replace(self.path, backup)
            self._chown(backup)
            return Config()

    def save(self, cfg: Config) -> None:
        folder = self.path.parent
        folder.mkdir(parents=True, exist_ok=True)
        self._chown(folder)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2))
        os.replace(tmp, self.path)
        self._chown(self.path)

    def add_favorite(self, name: str, lat: float, lon: float) -> Favorite:
        cfg = self.load()
        fav = Favorite(uuid.uuid4().hex[:8], name, lat, lon)
        cfg.favorites.append(fav)
        self.save(cfg)
        return fav

    def rename_favorite(self, id: str, name: str) -> Favorite:
        cfg = self.load()
        for i, fav in enumerate(cfg.favorites):
            if fav.id == id:
                cfg.favorites[i] = replace(fav, name=name)
                self.save(cfg)
                return cfg.favorites[i]
        raise KeyError(id)

    def remove_favorite(self, id: str) -> None:
        cfg = self.load()
        kept = [f for f in cfg.favorites if f.id != id]
        if len(kept) == len(cfg.favorites):
            raise KeyError(id)
        cfg.favorites = kept
        self.save(cfg)

    def set_last_applied(self, loc: Location | None) -> None:
        cfg = self.load()
        cfg.last_applied = loc
        self.save(cfg)

    def _chown(self, path: Path) -> None:
        if self.owner is not None:
            os.chown(path, *self.owner)
