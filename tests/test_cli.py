import os
import socket

import pytest
import uvicorn

from fakeloc import cli
from fakeloc.config import ConfigStore


@pytest.fixture
def env(monkeypatch, tmp_path):
    runs: list[dict] = []
    opened: list[str] = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(ConfigStore, "for_current_user", classmethod(lambda cls: cls(tmp_path / "c.json", None)))
    monkeypatch.setattr(uvicorn.Server, "run", lambda self: runs.append({"host": self.config.host, "port": self.config.port}))
    monkeypatch.setattr(cli, "open_browser_later", lambda url: opened.append(url))
    return runs, opened


def test_refuses_without_root(monkeypatch, capsys):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert cli.main([]) == 1
    assert "Rode com sudo: sudo fakeloc" in capsys.readouterr().err


def test_binds_localhost_only(env):
    runs, _ = env
    assert cli.main(["--no-browser", "--port", "0"]) == 0
    assert runs[0]["host"] == "127.0.0.1"


def test_default_port_8000(env, monkeypatch):
    runs, _ = env
    monkeypatch.setattr(cli, "port_is_free", lambda port: True)
    cli.main(["--no-browser"])
    assert runs[0]["port"] == 8000


def test_port_flag(env, monkeypatch):
    runs, _ = env
    monkeypatch.setattr(cli, "port_is_free", lambda port: True)
    cli.main(["--no-browser", "--port", "8123"])
    assert runs[0]["port"] == 8123


def test_opens_browser_unless_disabled(env, monkeypatch):
    _runs, opened = env
    monkeypatch.setattr(cli, "port_is_free", lambda port: True)
    cli.main([])
    assert opened == ["http://localhost:8000"]
    cli.main(["--no-browser"])
    assert opened == ["http://localhost:8000"]


def test_port_in_use(env, capsys):
    runs, _ = env
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert cli.main(["--no-browser", "--port", str(port)]) == 1
    assert f"A porta {port} já está em uso. Use --port." in capsys.readouterr().err
    assert runs == []


def test_watch_parent_calls_back_when_parent_exits():
    import subprocess
    import sys
    import threading

    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.2)"])
    gone = threading.Event()
    cli.watch_parent(child.pid, gone.set, interval=0.05)
    assert not gone.is_set()
    child.wait()
    assert gone.wait(2)


def test_parent_pid_option_starts_watcher(env, monkeypatch):
    watched: list[int] = []
    monkeypatch.setattr(cli, "watch_parent", lambda pid, on_gone, interval=1.0: watched.append(pid))
    assert cli.main(["--no-browser", "--port", "0", "--parent-pid", "4242"]) == 0
    assert watched == [4242]


def test_stop_server_asks_uvicorn_to_exit_then_forces(monkeypatch):
    import threading

    exited = threading.Event()
    monkeypatch.setattr(cli.os, "_exit", lambda code: exited.set())

    class FakeServer:
        should_exit = False

    server = FakeServer()
    cli.stop_server(server, grace=0.05)
    assert server.should_exit is True  # pede para o uvicorn encerrar sem depender de sinal
    assert exited.wait(2)  # e força a saída se ele travar
