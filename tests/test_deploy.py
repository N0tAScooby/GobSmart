"""The deployment files (deploy/*.yaml) are complete on their own, so they repeat each other.
These tests keep the repeated parts the same and the promises of the project true in every one."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FOLDER = next((p for p in (ROOT / "deploy",) if p.is_dir()), None)
pytestmark = pytest.mark.skipif(FOLDER is None, reason="deploy/ is not in this image")

DEPLOYMENTS = ["hosted", "piper", "voices", "local"]
EXTRA = {"piper": {"piper"}, "voices": {"pocket", "piper"}, "local": {"pocket", "piper", "ollama", "ollama-pull"}, "hosted": set()}


def load(name):
    return yaml.safe_load((FOLDER / f"{name}.yaml").read_text())


@pytest.mark.parametrize("name", DEPLOYMENTS)
def test_each_file_has_what_its_name_promises(name):
    services = set(load(name)["services"])
    assert services == {"anki", "app", "web"} | EXTRA[name]
    services_flag = set(filter(None, load(name)["services"]["app"]["environment"]["LOCAL_SERVICES"].split(",")))
    assert services_flag == EXTRA[name] - {"ollama-pull"}   # the app is told exactly what runs next to it


@pytest.mark.parametrize("name", DEPLOYMENTS)
def test_every_service_is_hardened_and_only_the_web_server_is_published(name):
    for service, spec in load(name)["services"].items():
        assert spec["read_only"] and spec["cap_drop"] == ["ALL"] and "no-new-privileges:true" in spec["security_opt"], service
        assert ("ports" in spec) == (service == "web"), service
        assert "profiles" not in spec, "a deployment has what it has: no profiles"
        if "image" in spec and "build" not in spec:
            assert "@sha256:" in spec["image"], f"{service}: pin images by digest"


@pytest.mark.parametrize("name", DEPLOYMENTS)
def test_only_networks_that_are_used_are_declared_and_internal_ones_stay_internal(name):
    spec = load(name)
    used = {n for s in spec["services"].values() for n in (s.get("networks") or [])}
    assert used == set(spec["networks"])
    for network in used - {"edge", "app_out", "anki_out", "ollama_out"}:
        assert spec["networks"][network] == {"internal": True}, network
    assert set(spec["services"]["app"]["networks"]) >= {"web_app", "anki", "app_out"}


def test_the_parts_every_deployment_shares_are_the_same_everywhere():
    first = load("hosted")
    for name in DEPLOYMENTS[1:]:
        other = load(name)
        for service in ("anki", "web"):
            assert other["services"][service] == first["services"][service], (name, service)
        app, base = dict(other["services"]["app"]), dict(first["services"]["app"])
        for key in ("environment", "networks"):   # the two things that differ by design
            app.pop(key), base.pop(key)
        assert app == base, name
    pocket = {n: load(n)["services"]["pocket"] for n in ("voices", "local")}
    assert pocket["voices"] == pocket["local"]
    assert load("piper")["services"]["piper"] == load("voices")["services"]["piper"]


def test_the_test_file_runs_without_a_network():
    assert load("test")["services"]["test"]["network_mode"] == "none"
