"""A stand-in for google-cloud-storage's Bucket and Blob, with Cloud Storage's precondition rules
(tasks T019; verification-notes.md: if_generation_match=0 means create-only, any other number
means "only if still this generation", else HTTP 412).

It raises the real google.api_core exceptions, so the tests check how gcp.py maps them.
"""
from pathlib import Path

from google.api_core.exceptions import NotFound, PreconditionFailed


class FakeBucket:
    def __init__(self):
        self.objects = {}            # name -> (bytes, generation)
        self.last_generation = 0
        self.upload_timeouts = {}    # name -> the timeout its last file upload was given

    def blob(self, name):
        return FakeBlob(self, name)

    def get_blob(self, name):
        if name not in self.objects:
            return None
        blob = FakeBlob(self, name)
        blob.generation = self.objects[name][1]
        return blob

    def list_blobs(self, prefix=""):
        return [self.get_blob(name) for name in sorted(self.objects) if name.startswith(prefix)]

    def check(self, name, if_generation_match):
        current = self.objects.get(name, (None, 0))[1]   # 0 stands for "no live object"
        if if_generation_match is not None and current != if_generation_match:
            raise PreconditionFailed(f"{name} is at generation {current}")

    def write(self, name, data):
        self.last_generation += 1
        self.objects[name] = (bytes(data), self.last_generation)
        return self.last_generation


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name, self.generation = bucket, name, None

    def upload_from_string(self, data, if_generation_match=None):
        self.bucket.check(self.name, if_generation_match)
        self.generation = self.bucket.write(self.name, data)

    def upload_from_filename(self, filename, if_generation_match=None, timeout=None):
        # The real library takes a timeout in seconds too; recorded so a test can check it.
        self.bucket.upload_timeouts[self.name] = timeout
        self.upload_from_string(Path(filename).read_bytes(), if_generation_match)

    def download_as_bytes(self, if_generation_match=None):
        if self.name not in self.bucket.objects:
            raise NotFound(self.name)
        self.bucket.check(self.name, if_generation_match)
        return self.bucket.objects[self.name][0]

    def download_to_filename(self, filename):
        Path(filename).write_bytes(self.download_as_bytes())

    def delete(self, if_generation_match=None):
        if self.name not in self.bucket.objects:
            raise NotFound(self.name)
        self.bucket.check(self.name, if_generation_match)
        del self.bucket.objects[self.name]
