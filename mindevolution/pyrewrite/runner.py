"""Disposable Docker execution. No fallback to host execution."""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import uuid

from .genome import Genome, MAX_WIRE
from .worker import WORKER

class RunError(RuntimeError):
    """Candidate failed, exceeded a limit, or violated the wire protocol."""

class DockerRunner:
    def __init__(self, *, image: str = "python:3.13-slim", timeout: float = 15.0):
        if not isinstance(image, str) or not image or image.startswith("-") or any(c.isspace() for c in image):
            raise ValueError("invalid operator-selected image")
        if not 1 <= timeout <= 120:
            raise ValueError("timeout must be 1..120 seconds")
        self.image = image
        self.timeout = float(timeout)
        self._identity = None

    def image_identity(self) -> str:
        if self._identity is not None:
            return self._identity
        try:
            p = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", self.image],
                               capture_output=True, text=True, timeout=10, check=True)
            identity = p.stdout.strip()
            if not re.fullmatch(r'sha256:[a-f0-9]{64}',identity):
                raise RunError('invalid Docker image identity')
            self._identity = identity
            return identity
        except (OSError, subprocess.SubprocessError) as exc:
            raise RunError("Docker image unavailable; provision it explicitly") from exc

    def _invoke(self, genome: Genome, operation: str, **payload):
        wire = json.dumps({"files":genome.data(),"operation":operation,**payload},
                          ensure_ascii=False,allow_nan=False).encode()
        if len(wire) > MAX_WIRE:
            raise RunError("request exceeds wire budget")
        name = "mindevolution-" + uuid.uuid4().hex
        command = ["docker","run","--rm","--pull=never","--name",name,
                   "--network=none","--read-only","--cap-drop=ALL",
                   "--security-opt=no-new-privileges","--user=65534:65534",
                   "--memory=128m","--memory-swap=128m","--cpus=1",
                   "--pids-limit=32","--ipc=none","--ulimit","nofile=64:64",
                   "--ulimit","core=0:0","--log-driver=none",
                   "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777",
                   "--workdir=/tmp","--interactive","--entrypoint=python",
                   self.image_identity(),"-I","-B","-c",WORKER]
        try:
            process = subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE)
        except OSError as exc:
            raise RunError("Docker runtime unavailable; no host fallback") from exc
        exceeded = threading.Event()
        chunks = {"stdout":bytearray(),"stderr":bytearray()}
        def read(stream, key, limit):
            try:
                while True:
                    block = stream.read1(8192)
                    if not block:
                        break
                    if len(chunks[key]) + len(block) > limit:
                        exceeded.set()
                        break
                    chunks[key].extend(block)
            except OSError:
                exceeded.set()

        def write():
            try:
                process.stdin.write(wire)
                process.stdin.close()
            except (OSError, ValueError):
                pass

        threads = [threading.Thread(target=read,args=(process.stdout,"stdout",MAX_WIRE),daemon=True),
                   threading.Thread(target=read,args=(process.stderr,"stderr",65536),daemon=True),
                   threading.Thread(target=write,daemon=True)]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + self.timeout
        failure = None
        try:
            while process.poll() is None:
                if exceeded.is_set():
                    raise RunError("candidate output exceeded limit")
                if time.monotonic() >= deadline:
                    raise RunError("candidate timed out")
                time.sleep(0.02)
            for thread in threads:
                thread.join(max(0,deadline-time.monotonic()))
            if any(t.is_alive() for t in threads) or exceeded.is_set():
                raise RunError("candidate output incomplete or excessive")
            if process.returncode:
                raise RunError("candidate exited unsuccessfully")
        except BaseException as exc:
            failure = exc
            raise
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            if failure is not None:
                try:
                    subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL,timeout=10)
                except (OSError, subprocess.SubprocessError):
                    pass
            for thread in threads:
                thread.join(0.2)
            for stream in (process.stdin,process.stdout,process.stderr):
                if not stream.closed and not any(t.is_alive() for t in threads):
                    stream.close()
        try:
            response = json.loads(chunks["stdout"])
            if type(response) is not dict or set(response) != {"result"}:
                raise ValueError("invalid response envelope")
            return response["result"]
        except (ValueError,RecursionError) as exc:
            raise RunError("invalid candidate response") from exc

    def solve(self, genome: Genome, inputs: tuple[tuple[int,...],...]) -> tuple[int,...]:
        from ..program import integer
        raw = self._invoke(genome,"solve",inputs=inputs)
        if type(raw) is not list or len(raw) != len(inputs):
            raise RunError("invalid result count")
        try:
            return tuple(integer(x) for x in raw)
        except ValueError as exc:
            raise RunError("non-integer or out-of-range answer") from exc

    def rewrite(self, genome: Genome, context: dict) -> tuple[Genome,...]:
        raw = self._invoke(genome,"rewrite",context=context)
        if type(raw) is not list or len(raw) > 4:
            raise RunError("rewrite must return up to four source bundles")
        try:
            return tuple(Genome.from_data(item) for item in raw)
        except (ValueError,UnicodeError) as exc:
            raise RunError("invalid candidate genome") from exc

    def json_solve(self, genome: Genome, inputs: tuple) -> tuple:
        raw = self._invoke(genome,"json_solve",inputs=inputs)
        if type(raw) is not list or len(raw) != len(inputs):
            raise RunError("invalid structured result count")
        return tuple(raw)

    def invent(self, genome: Genome, context: dict):
        return self._invoke(genome,"invent",context=context)

    def world_sample(self, genome: Genome, seed: int, count: int) -> tuple:
        if type(seed) is not int or type(count) is not int or not 1 <= count <= 96:
            raise ValueError("invalid sampling request")
        raw = self._invoke(genome, "world_sample", seed=seed, count=count)
        if type(raw) is not list or len(raw) != count:
            raise RunError("invalid sample count")
        return tuple(raw)

    def world_answer(self, genome: Genome, inputs: tuple) -> tuple:
        if not 1 <= len(inputs) <= 96:
            raise ValueError("invalid oracle input count")
        raw = self._invoke(genome, "world_answer", inputs=inputs)
        if type(raw) is not list or len(raw) != len(inputs):
            raise RunError("invalid oracle answer count")
        return tuple(raw)

    def app_episode(self, genome: Genome, episode: dict):
        return self._invoke(genome, "app_episode", episode=episode)

    def app_propose(self, genome: Genome, context: dict):
        raw = self._invoke(genome, "app_propose", context=context)
        try:
            return Genome.from_data(raw)
        except (ValueError,TypeError,UnicodeError) as exc:
            raise RunError("invalid application source proposal") from exc
