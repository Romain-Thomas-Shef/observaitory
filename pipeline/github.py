"""Read a public GitHub repository at one fixed commit."""

import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import httpx

from pipeline.http import USER_AGENT, get, post

API = "https://api.github.com"
SITE = "https://github.com"
# Trailer lines that credit someone or something with a commit.
_TRAILER = re.compile(
    r"^[^\w\n]*(co-authored-by|authored-by|assisted-by|agent-model|agent-platform|generated[- ]by|"
    r"generated with|made with)\b.*$",
    re.I | re.M,
)
# Links and e-mail addresses in trailers name no AI, and some name people.
_ADDRESS = re.compile(r"<[^>]*>|\(?https?://[^\s)]*\)?")
RAW = "https://raw.githubusercontent.com"
GRAPHQL = f"{API}/graphql"
ASKED_AT_ONCE = 50  # repositories in one query
_PULL = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)$")


class Repository:
    """Everything is read at the commit that was newest at the start, so it is consistent."""

    def __init__(self, client: httpx.Client, name: str) -> None:
        self._client = client
        self.name = name
        self.commit: str = self._api("commits/HEAD")["sha"]

    def _api(self, path: str):  # noqa: ANN202
        headers = {"Accept": "application/vnd.github+json"}
        # The token is for the API only; it is never sent to another host.
        if token := os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
        return get(self._client, f"{API}/repos/{self.name}/{path}", headers=headers).json()

    def files(self, folder: str, *, recursive: bool = False) -> dict[str, str]:
        """Return the files in a folder, by path inside it, with their git hashes."""
        tree = quote(f"{self.commit}:{folder}", safe="")
        listing = self._api(f"git/trees/{tree}" + ("?recursive=1" if recursive else ""))
        if listing["truncated"]:
            raise RuntimeError(f"{self.name}: GitHub cut the list of files in {folder} short")
        return {entry["path"]: entry["sha"] for entry in listing["tree"] if entry["type"] == "blob"}

    def folders(self, folder: str) -> dict[str, str]:
        """Return the folders directly in a folder, by name, with their git hashes."""
        tree = quote(f"{self.commit}:{folder}", safe="")
        listing = self._api(f"git/trees/{tree}")
        if listing["truncated"]:
            raise RuntimeError(f"{self.name}: GitHub cut the list of folders in {folder} short")
        return {entry["path"]: entry["sha"] for entry in listing["tree"] if entry["type"] == "tree"}

    def read(self, path: str, commit: str | None = None) -> str:
        """Return the text of a file."""
        return self.content(path, commit).decode("utf-8", errors="replace")

    def content(self, path: str, commit: str | None = None) -> bytes:
        """Return the bytes of a file, such as a compressed one."""
        url = f"{RAW}/{self.name}/{commit or self.commit}/{quote(path)}"
        return get(self._client, url).content

    def added_by(self, folder: str) -> dict[str, str]:
        """Return, for each file ever added under a folder, the trailer lines of the oldest commit
        that added it, by path in the repository.

        Read from a clone without file contents: one fetch, and no API requests.
        """
        with tempfile.TemporaryDirectory() as clone:
            git = ["git", "-c", f"http.userAgent={USER_AGENT}"]
            subprocess.run(
                [*git, "clone", "--quiet", "--filter=blob:none", "--no-checkout"]
                + ["--single-branch", f"{SITE}/{self.name}.git", clone],
                check=True,
                timeout=600,
            )
            log = subprocess.run(
                [*git, "-C", clone, "log", "--diff-filter=A", "--format=%x00%B%x01"]
                + ["--name-only", self.commit, "--", folder],
                check=True,
                timeout=600,
                capture_output=True,
                text=True,
            ).stdout
        return added_by(log)

    def texts(self, *patterns: str) -> dict[str, str]:
        """Return the files that match any of the patterns, by path in the repository.

        Patterns are those of `.gitignore`: "/docs/*.md" is the Markdown files directly in docs.
        Read from a clone without history that holds only these files: one download, instead of a
        request for each file.
        """
        with tempfile.TemporaryDirectory() as clone:
            git = ["git", "-c", f"http.userAgent={USER_AGENT}", "-C", clone]
            url = f"{SITE}/{self.name}.git"
            for command in (
                ["init", "--quiet"],
                ["remote", "add", "origin", url],
                # Files are fetched at the checkout, together, and only those that match.
                ["config", "remote.origin.promisor", "true"],
                ["config", "remote.origin.partialclonefilter", "blob:none"],
                ["fetch", "--quiet", "--depth=1", "--filter=blob:none", "origin", self.commit],
                ["sparse-checkout", "set", "--no-cone", "--stdin"],
                ["checkout", "--quiet", self.commit],
            ):
                subprocess.run(
                    [*git, *command],
                    check=True,
                    timeout=600,
                    text=True,
                    input="\n".join(patterns) if "--stdin" in command else None,
                )
            root = Path(clone)
            return {
                path.relative_to(root).as_posix(): path.read_text("utf-8", errors="replace")
                for path in root.rglob("*")
                if path.is_file()
                and not path.is_symlink()
                and path.relative_to(root).parts[0] != ".git"
            }

    def history(self, path: str) -> list[tuple[str, datetime]]:
        """Return the last 100 commits that changed a file, newest first, with their dates."""
        commits = self._api(f"commits?sha={self.commit}&per_page=100&path={quote(path)}")
        return [
            (c["sha"], datetime.fromisoformat(c["commit"]["committer"]["date"]).astimezone(UTC))
            for c in commits
        ]


def added_by(log: str) -> dict[str, str]:
    """Read `git log --diff-filter=A --format=%x00%B%x01 --name-only`: newest commit first."""
    added: dict[str, str] = {}
    for commit in reversed(log.split("\x00")[1:]):
        message, _, names = commit.partition("\x01")
        trailers = "\n".join(_ADDRESS.sub("", m[0]) for m in _TRAILER.finditer(message))
        for name in names.split("\n"):
            if name.strip():
                added.setdefault(name.strip(), trailers)
    return added


def pull_request_bodies(client: httpx.Client, urls: list[str]) -> dict[str, str]:
    """Return the description of each pull request, by its address.

    A pull request that is gone, or an address that is not one, has an empty description. One that
    GitHub could not read this time is left out.
    """
    wanted = [(url, m) for url in dict.fromkeys(urls) if (m := _PULL.match(url))]
    answers = _ask(
        client,
        [(m[1], m[2], f"pullRequest(number: {m[3]}) {{ body }}", "pullRequest") for _, m in wanted],
    )
    bodies = {url: "" for url in urls if not _PULL.match(url)}
    for (url, _), (read, pull) in zip(wanted, answers, strict=True):
        if pull is not None or read == "gone":
            bodies[url] = (pull or {}).get("body") or ""
    return bodies


def file_texts(
    client: httpx.Client, files: list[tuple[str, str, str]]
) -> dict[tuple[str, str, str], str | None]:
    """Return the text of files in any public repositories, by (repository, commit, path).

    A file that is not there, or whose repository is gone, is None. One that GitHub could not read
    this time is left out.
    """
    wanted = [file for file in dict.fromkeys(files) if file[0].count("/") == 1]
    answers = _ask(
        client,
        [
            (
                *name.split("/"),
                f"object(expression: {json.dumps(commit + ':' + path)})"
                " { ... on Blob { text } }",
                "object",
            )
            for name, commit, path in wanted
        ],
    )
    texts: dict[tuple[str, str, str], str | None] = {f: None for f in files if f not in wanted}
    for file, (read, blob) in zip(wanted, answers, strict=True):
        if read:
            texts[file] = (blob or {}).get("text")
    return texts


def _ask(
    client: httpx.Client, questions: list[tuple[str, str, str, str]]
) -> Iterator[tuple[Literal["there", "gone", ""], dict[str, Any] | None]]:
    """Ask GitHub's query API one thing of each repository: (owner, name, question, its field).

    50 to a query; the API answers only with a token. For each, say whether the repository was
    read ("there"), does not exist or lacks what was asked ("gone"), or could not be read this
    time (""): the answer then has a `null` in its place, and the reason in a list of errors.
    """
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GitHub's query API needs GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"}
    for start in range(0, len(questions), ASKED_AT_ONCE):
        batch = questions[start : start + ASKED_AT_ONCE]
        fields = " ".join(
            f"p{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) "
            f"{{ {question} }}"
            for i, (owner, name, question, _) in enumerate(batch)
        )
        query = "{" + fields + "}"
        data = post(client, GRAPHQL, json={"query": query}, headers=headers).json()
        errors = {
            error["path"][0]: error.get("type")
            for error in data.get("errors") or []
            if error.get("path")
        }
        for i, (_, _, _, field) in enumerate(batch):
            repository = (data.get("data") or {}).get(f"p{i}")
            error = errors.get(f"p{i}")
            if error == "NOT_FOUND":
                yield "gone", None
            elif error or repository is None:
                yield "", None
            else:
                yield "there", repository.get(field)
