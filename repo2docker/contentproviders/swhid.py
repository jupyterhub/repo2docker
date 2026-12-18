import io
import os
import re
import shutil
import tarfile
import time
from os import path

import requests

from .. import __version__
from ..utils import copytree, safe_join
from .base import ContentProvider

# https://docs.softwareheritage.org/devel/swh-model/persistent-identifiers.html#syntax
SWHID_OBJECT_ID_REGEXP = re.compile(r"^[0-9a-f]{40}$")
# only parse/check the <identifier_core> of the swhid
SWHID_REGEXP = re.compile(
    r"^swh:(?P<version>\d+):(?P<type>ori|cnt|rev|dir|snp|rel):(?P<hash>[0-9a-f]{40})$"
)


def parse_swhid(swhid):
    m = SWHID_REGEXP.match(swhid.split(";")[0])
    if m:
        return m.groupdict()


class Swhid(ContentProvider):
    """Provide contents of a repository identified by a SWHID."""

    retry_delay = 5

    def __init__(self):
        self.swhid = None
        self.base_url = "https://archive.softwareheritage.org/api/1"
        self.session = requests.Session()
        self.session.headers.update(
            {
                "user-agent": f"repo2docker {__version__}",
            }
        )

    def set_auth_token(self, token):
        header = {"Authorization": f"Bearer {token}"}
        self.session.headers.update(header)

    def _request(self, url, method="GET"):
        if not url.endswith("/"):
            url = url + "/"

        for retries in range(3):
            try:
                resp = self.session.request(method, url)
                if resp.ok:
                    break
            except requests.ConnectionError:
                time.sleep(self.retry_delay)

        return resp

    @property
    def content_id(self):
        """The SWHID record ID used for content retrival"""
        return self.swhid

    def detect(self, swhid, ref=None, extra_args=None):
        swhid_dict = parse_swhid(swhid)

        if (
            swhid_dict
            and swhid_dict["type"] in ("dir", "rev")
            and swhid_dict["version"] == "1"
        ):
            return {"swhid": swhid, "swhid_obj": swhid_dict}

    def fetch_directory(self, dir_hash, output_dir):
        if not SWHID_OBJECT_ID_REGEXP.match(dir_hash):
            raise ValueError(f"Invalid SWHID directory hash: {dir_hash}")
        url = f"{self.base_url}/vault/directory/{dir_hash}/"
        yield f"Fetching directory {dir_hash} from {url}\n"
        resp = self._request(url, "POST")
        receipt = resp.json()
        status = receipt["status"]
        assert status != "failed", receipt
        while status not in ("failed", "done"):
            time.sleep(self.retry_delay)
            resp = self._request(url)
            status = resp.json()["status"]
        if status == "failed":
            yield "Error preparing the directory for download"
            raise Exception()
        resp = self._request(resp.json()["fetch_url"])
        archive = tarfile.open(fileobj=io.BytesIO(resp.content))
        archive.extractall(path=output_dir, filter="data")
        # the output_dir should have only one subdir named after the dir_hash
        # move its content one level up
        extracted_dir = safe_join(output_dir, dir_hash)
        copytree(extracted_dir, output_dir, symlinks=True)
        shutil.rmtree(extracted_dir)
        yield f"Fetched files: {os.listdir(output_dir)}\n"

    def fetch(self, spec, output_dir, yield_output=False):
        swhid = spec["swhid"]
        swhid_obj = spec["swhid_obj"]

        if swhid_obj["type"] == "rev":
            # need to get the directory for this revision
            sha1git = swhid_obj["hash"]
            url = f"{self.base_url}/revision/{sha1git}/"
            yield f"Fetching revision {sha1git} from {url}\n"
            resp = self._request(url)
            assert resp.ok, (resp.content, self.session.headers)
            directory = resp.json()["directory"]
            if not SWHID_OBJECT_ID_REGEXP.match(directory):
                raise ValueError(f"Invalid SWHID directory hash: {directory}")
            self.swhid = f"swh:1:dir:{directory}"
            yield from self.fetch_directory(directory, output_dir)
        elif swhid_obj["type"] == "dir":
            self.swhid = swhid
            yield from self.fetch_directory(swhid_obj["hash"], output_dir)
