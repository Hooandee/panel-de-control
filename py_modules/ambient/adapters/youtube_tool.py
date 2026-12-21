"""Runs under the session user, outside Decky's Python environment."""
import fcntl
import hashlib
import os
import platform
import resource
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

BUILDS = {
    "x86_64": ("yt-dlp_linux", "57fb976d662123be366065e364f0f4a8924007c2988c7b1ca3b309201333cc7a",
               "96d071a7efe3104f3aab665ea4cfd7be8268a9b0e1ecdb4648b0108da91dd909"),
    "aarch64": ("yt-dlp_linux_aarch64", "13bfe554bc33a4c476a57f95484ddc3003a67d57381002ce2193005b84cbb81a",
                "038787cef2029b4c8260abfea17bbfd7b7af2d62e023d4d629d0006848c36df1"),
}


def install(root, repo, asset, digest):
    target = root / asset.removesuffix(".zip")
    version = target.with_suffix(".version")
    if target.is_file() and version.is_file() and version.read_text() == digest:
        return target
    with tempfile.TemporaryDirectory(dir=root) as folder:
        path = Path(folder) / asset
        sha = hashlib.sha256()
        with urllib.request.urlopen(f"https://github.com/{repo}/{asset}", timeout=25) as response, path.open("wb") as out:
            while block := response.read(256 * 1024):
                if out.tell() + len(block) > 64 * 1024**2:
                    raise ValueError("size")
                sha.update(block)
                out.write(block)
        if sha.hexdigest() != digest:
            raise ValueError("digest")
        if asset.endswith(".zip"):
            with zipfile.ZipFile(path) as archive:
                path = Path(archive.extract("deno", folder))
        path.chmod(0o700)
        path.replace(target)
        version.write_text(digest)
    return target


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit(1)
    root = Path.home() / ".cache" / "pdc-soundtracks"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    arch = platform.machine()
    asset, tool_hash, deno_hash = BUILDS[arch]
    if shutil.disk_usage(root).free < 512 * 1024**2:
        sys.exit(2)
    with (root / ".install").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tool = install(root, "yt-dlp/yt-dlp/releases/download/2026.12.12", asset, tool_hash)
        deno = install(root, "denoland/deno/releases/download/v2.9.9", f"deno-{arch}-unknown-linux-gnu.zip", deno_hash)
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024**2, 64 * 1024**2))
    os.execv(tool, [str(tool), "--ignore-config", "--no-plugin-dirs", "--no-playlist", "--no-progress",
                    "--socket-timeout", "12", "--retries", "1", "--js-runtimes", f"deno:{deno}", *sys.argv[1:]])
