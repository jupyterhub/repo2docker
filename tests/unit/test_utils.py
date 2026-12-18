"""
Tests for repo2docker/utils.py
"""

import os
import platform
import subprocess
import tempfile
from zipfile import ZipFile

import pytest
import traitlets

from repo2docker import utils


def test_capture_cmd_no_capture_success():
    # This should succeed
    for line in utils.execute_cmd(["/bin/bash", "-c", "echo test"]):
        pass


def test_capture_cmd_no_capture_fail():
    with pytest.raises(subprocess.CalledProcessError):
        for line in utils.execute_cmd(["/bin/bash", "-c", "e "]):
            pass


def test_capture_cmd_capture_success():
    # This should succeed
    for line in utils.execute_cmd(["/bin/bash", "-c", "echo test"], capture=True):
        assert line == "test\n"


def test_capture_cmd_noeol_capture_success():
    # This should succeed
    lines = list(
        utils.execute_cmd(["/bin/bash", "-c", "echo -en 'test\ntest'"], capture=True)
    )
    assert lines == ["test\n", "test"]


def test_capture_cmd_capture_fail():
    with pytest.raises(subprocess.CalledProcessError):
        for line in utils.execute_cmd(
            ["/bin/bash", "-c", "echo test; exit 1 "], capture=True
        ):
            assert line == "test\n"


def test_chdir(tmpdir):
    d = str(tmpdir.mkdir("cwd"))
    cur_cwd = os.getcwd()
    with utils.chdir(d):
        assert os.getcwd() == d
    assert os.getcwd() == cur_cwd


def test_byte_spec_validation():
    bs = utils.ByteSpecification()

    assert bs.validate(None, 1) == 1
    assert bs.validate(None, 1.0) == 1.0

    assert bs.validate(None, "1K") == 1024
    assert bs.validate(None, "1M") == 1024 * 1024
    assert bs.validate(None, "1G") == 1024 * 1024 * 1024
    assert bs.validate(None, "1T") == 1024 * 1024 * 1024 * 1024

    with pytest.raises(traitlets.TraitError):
        bs.validate(None, "NK")

    with pytest.raises(traitlets.TraitError):
        bs.validate(None, "1m")


@pytest.mark.parametrize(
    "input,expected",
    [
        (["8888:8888"], {"8888/tcp": "8888"}),
        (["8888:4321"], {"4321/tcp": "8888"}),
        (["8888:4321/udp"], {"4321/udp": "8888"}),
        (["8888:4321/udp", "8888:4321/tcp"], {"4321/udp": "8888", "4321/tcp": "8888"}),
        (["127.0.0.1:80:8000"], {"8000/tcp": ("127.0.0.1", "80")}),
        (["8888:4321", "1234:12345"], {"4321/tcp": "8888", "12345/tcp": "1234"}),
    ],
)
def test_valid_port_mapping(input, expected):
    actual = utils.validate_and_generate_port_mapping(input)
    assert actual == expected


@pytest.mark.parametrize("port_spec", ["a8888:8888", "888:888/abc"])
def test_invalid_port_mapping(port_spec):
    with pytest.raises(ValueError) as e:
        utils.validate_and_generate_port_mapping([port_spec])

    assert f'Port specification "{port_spec}"' in str(e.value)


def test_deep_get():
    data = {"data": {"files": [1, 2, 3]}}
    assert utils.deep_get(data, "data.files.0") == 1
    assert utils.deep_get(data, "data.files.1") == 2
    assert utils.deep_get(data, "data.files") == [1, 2, 3]
    assert utils.deep_get(data, "data") == {"files": [1, 2, 3]}


def test_is_doi():
    assert utils.is_doi("10.1234/jshd123") != None
    assert utils.is_doi("10.1234/JSHD.8192") != None
    assert utils.is_doi("doi.org/10.1234/jshd123") != None
    assert utils.is_doi("http://doi.org/10.1234/jshd123") != None
    assert utils.is_doi("https://doi.org/10.1234/jshd123") != None
    assert utils.is_doi("http://dx.doi.org/10.1234/jshd123") != None
    assert utils.is_doi("101234/jshd123") == None
    assert utils.is_doi("https://mybinder.org") == None


def test_normalize_doi():
    assert utils.normalize_doi("10.1234/jshd123") == "10.1234/jshd123"
    assert utils.normalize_doi("10.1234/JSHD.8192") == "10.1234/JSHD.8192"
    assert utils.normalize_doi("doi.org/10.1234/jshd123") == "10.1234/jshd123"
    assert utils.normalize_doi("http://doi.org/10.1234/jshd123") == "10.1234/jshd123"
    assert utils.normalize_doi("https://doi.org/10.1234/jshd123") == "10.1234/jshd123"
    assert utils.normalize_doi("http://dx.doi.org/10.1234/jshd123") == "10.1234/jshd123"


def test_open_guess_encoding():
    data = "Rică nu știa să zică râu, rățușcă, rămurică."
    with tempfile.NamedTemporaryFile(mode="wb") as test_file:
        test_file.write(str.encode(data, "utf-16"))
        test_file.seek(0)
        with utils.open_guess_encoding(test_file.name) as fd:
            assert fd.read() == data


@pytest.mark.parametrize(
    "req, is_local",
    [
        ("-r requirements.txt", True),
        ("-e .", True),
        ("--editable=.", True),
        (
            "--editable=git+https://github.com/popgensims/stdpopsim.git#egg=stdpopsim-master",
            False,
        ),
        ("file://subdir", True),
        ("file://./subdir", True),
        ("git://github.com/jupyterhub/repo2docker", False),
        ("git+https://github.com/jupyterhub/repo2docker", False),
        ("numpy", False),
        ("# -e .", False),
        ("--pre", False),
        # pip ignores the package name and treats this like `--pre` on a line
        # by itself
        ("--pre pandas", False),
        # These are invalid lines as far as pip is concerned, check that our
        # code is robust and continues running
        ("--unrecognized", False),
        ("-e", False),
    ],
)
def test_local_pip_requirement(req, is_local):
    assert utils.is_local_pip_requirement(req) == is_local


@pytest.mark.parametrize(
    "machine_name,expected",
    [
        ("x86_64", "linux/amd64"),
        ("aarch64", "linux/arm64"),
        ("arm64", "linux/arm64"),
        ("other", "linux/amd64"),
    ],
)
def test_get_platform(monkeypatch, machine_name, expected):
    monkeypatch.setattr(platform, "machine", lambda: machine_name)
    assert utils.get_platform() == expected


@pytest.mark.parametrize(
    "target,allowed",
    [
        ("etc/something", True),
        ("../bar", True),
        ("../../bar", True),
        ("../../../bar", False),
        ("/foo", False),
    ],
)
def test_validate_symlinks(tmp_path, target, allowed):
    dest_dir = tmp_path / "a" / "b"
    dest_dir.mkdir(parents=True)
    os.symlink(target, dest_dir / "test-symlink")
    if allowed:
        utils.validate_symlinks(tmp_path)
    else:
        with pytest.raises(ValueError) as exc_info:
            utils.validate_symlinks(tmp_path)
        assert exc_info.value.args[0].startswith("Illegal symlink: ")


@pytest.mark.parametrize(
    "parts,expected",
    [
        (("file.txt",), "file.txt"),
        (("sub/file.txt",), "sub/file.txt"),
        (("sub", "nested/file.txt"), "sub/nested/file.txt"),
        (("", "file.txt"), "file.txt"),
        (("./file.txt",), "file.txt"),
        ((".",), ""),
        (("./",), ""),
        (("",), ""),
    ],
)
def test_safe_join_valid(tmp_path, parts, expected):
    result = utils.safe_join(tmp_path, *parts)
    assert result == tmp_path.resolve() / expected


@pytest.mark.parametrize(
    "parts",
    [
        ("../file.txt",),
        # We shouldn't receive ".." from an external resource even if it's
        # still within the repo
        ("sub/../file.txt",),
        ("sub/../../file.txt",),
        ("sub", "..", "..", "file.txt"),
        ("/absolute/file.txt",),
        ("sub", "/absolute/file.txt"),
        ("null\x00.txt",),
    ],
)
def test_safe_join_invalid(tmp_path, parts):
    with pytest.raises(ValueError):
        utils.safe_join(tmp_path, *parts)


def test_safe_extract_zip_valid(tmp_path):
    zip_path = tmp_path / "valid.zip"
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    with ZipFile(zip_path, "w") as zf:
        zf.writestr("./", "")
        zf.writestr("sub/file.txt", "hello")
    with ZipFile(zip_path, "r") as zf:
        utils.safe_extract_zip(zf, out_dir)
    assert (out_dir / "sub" / "file.txt").read_text() == "hello"


@pytest.mark.parametrize(
    "archive_path",
    [
        "../invalid.txt",
        "sub/../../invalid.txt",
        "/tmp/invalid.txt",
    ],
)
def test_safe_extract_zip_invalid(tmp_path, archive_path):
    zip_path = tmp_path / "invalid-zip.zip"
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    with ZipFile(zip_path, "w") as zf:
        zf.writestr("allowed.txt", "hello")
        zf.writestr(archive_path, "not-allowed")
    with ZipFile(zip_path, "r") as zf:
        with pytest.raises(ValueError):
            utils.safe_extract_zip(zf, out_dir)
    assert not (out_dir / "allowed.txt").exists()
    assert not (tmp_path / "invalid.txt").exists()
