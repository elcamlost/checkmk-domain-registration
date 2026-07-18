import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import package as pkg  # noqa: E402


@pytest.fixture(scope="module")
def mkp_path(tmp_path_factory):
    output = tmp_path_factory.mktemp("mkp") / f"{pkg.PKG_NAME}.mkp"
    pkg.build_mkp(output)
    return output


@pytest.fixture(scope="module")
def mkp(mkp_path):
    return tarfile.open(mkp_path, "r:gz")


@pytest.fixture(scope="module")
def info_json(mkp):
    return json.loads(mkp.extractfile("info.json").read())


@pytest.fixture(scope="module")
def plugins_tar(mkp, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("plugins")
    mkp.extract("cmk_addons_plugins.tar", tmp)
    return tarfile.open(tmp / "cmk_addons_plugins.tar")


class TestMkpStructure:
    def test_mkp_contains_info(self, mkp):
        assert "info" in mkp.getnames()

    def test_mkp_contains_info_json(self, mkp):
        assert "info.json" in mkp.getnames()

    def test_mkp_contains_plugins_tar(self, mkp):
        assert "cmk_addons_plugins.tar" in mkp.getnames()


class TestInfoJson:
    def test_valid_json(self, info_json):
        assert isinstance(info_json, dict)

    def test_usable_until_is_null(self, info_json):
        assert info_json["version.usable_until"] is None

    def test_name(self, info_json):
        assert info_json["name"] == pkg.PKG_NAME

    def test_version(self, info_json):
        assert info_json["version"] == pkg.PLUGIN_VERSION

    def test_min_required(self, info_json):
        assert info_json["version.min_required"] == pkg.CHECKMK_MIN_VERSION

    def test_files_keys(self, info_json):
        assert set(info_json["files"].keys()) == {"cmk_addons_plugins"}

    def test_num_files_matches(self, info_json):
        total = sum(len(v) for v in info_json["files"].values())
        assert info_json["num_files"] == total


class TestPluginsTar:
    def _names(self, plugins_tar):
        return plugins_tar.getnames()

    def test_contains_special_agent(self, plugins_tar):
        assert f"{pkg.PKG_NAME}/libexec/agent_{pkg.PKG_NAME}" in self._names(plugins_tar)

    def test_special_agent_is_executable(self, plugins_tar):
        member = plugins_tar.getmember(f"{pkg.PKG_NAME}/libexec/agent_{pkg.PKG_NAME}")
        assert member.mode & 0o111

    def test_contains_server_side_calls(self, plugins_tar):
        assert f"{pkg.PKG_NAME}/server_side_calls/{pkg.PKG_NAME}.py" in self._names(plugins_tar)

    def test_contains_agent_based(self, plugins_tar):
        assert f"{pkg.PKG_NAME}/agent_based/{pkg.PKG_NAME}.py" in self._names(plugins_tar)

    def test_contains_rulesets(self, plugins_tar):
        assert f"{pkg.PKG_NAME}/rulesets/{pkg.PKG_NAME}.py" in self._names(plugins_tar)

    def test_contains_graphing(self, plugins_tar):
        assert f"{pkg.PKG_NAME}/graphing/{pkg.PKG_NAME}.py" in self._names(plugins_tar)

    def test_contains_checkman(self, plugins_tar):
        assert f"{pkg.PKG_NAME}/checkman/{pkg.PKG_NAME}" in self._names(plugins_tar)
