"""Stable and Early for each theme: what this device should be offered, and installing it from where it is kept."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from connect_client import ConnectClient, ConnectError, LinkCode
from release_channels import (
    EARLY,
    MAX_SIGNED_LIST_BYTES,
    STABLE,
    Build,
    ChannelChoices,
    NewestList,
    Offer,
    Product,
    ReleaseList,
    current_channel,
    resolve_offer,
)
from theme_access import AccessRecord
from theme_keeps import Answer, ThemeKeeps
from theme_remote import ThemeRemoteError, ThemeRemoteService, _runtime_meets
from theme_remote_contract import ThemeContractError
from theme_transport import ThemeHttpTransport, ThemeTransportError

RELEASES_PATH = "themes/v1/releases.json"
_FRESH_SECONDS = 15 * 60
_RETRY_SECONDS = 60
# Connect looks at each charge every day, so asking more often tells nothing new.
_REVIEW_SECONDS = 6 * 60 * 60
# Longer than any code lives.
_LINK_KEPT_SECONDS = 60 * 60
_INSTALLABLE = frozenset({"install", "update", "return"})


def _themes(known: ReleaseList) -> dict[str, Product]:
    return {
        product.id: product
        for product in known.products.values()
        if product.kind == "theme" and all("any" in build.artifacts for build in product.builds.values())
    }


@dataclass
class _LinkWait:
    link: LinkCode
    since: float
    checks: int = 0


class ThemeChannelService:
    def __init__(
        self,
        pages_base_url: str,
        *,
        transport: ThemeHttpTransport,
        remote: ThemeRemoteService,
        connect: ConnectClient,
        choices: ChannelChoices,
        newest: NewestList,
        record: AccessRecord,
        keeps: ThemeKeeps,
        panel_version: Callable[[], str],
        installed: Callable[[], Mapping[str, str]],
        clock: Callable[[], float] = time.monotonic,
    ):
        self._base = pages_base_url
        self._transport = transport
        self._remote = remote
        self._connect = connect
        self._choices = choices
        self._newest = newest
        self._record = record
        self._keeps = keeps
        self._panel_version = panel_version
        self._installed = installed
        self._clock = clock
        self._lock = threading.Lock()
        self._read_at: float | None = None
        self._failed_at: float | None = None
        self._failure: str | None = None
        self._links: dict[str, _LinkWait] = {}

    def check(self, force: bool = False) -> dict[str, object]:
        """Until a first signed list is seen, Panel keeps working from the stable catalog alone."""
        if not self._newest.enabled:
            return {"status": "unavailable", "code": "channel_disabled"}
        with self._lock:
            read_at, failed_at = self._read_at, self._failed_at
        known = self._newest.get()
        if not force and failed_at is not None and self._clock() - failed_at < _RETRY_SECONDS:
            if known is None:
                return {"status": "unavailable", "code": "retry_later"}
        elif force or known is None or read_at is None or self._clock() - read_at >= _FRESH_SECONDS:
            try:
                known = self._fetch()
            except (ThemeTransportError, ThemeContractError) as error:
                if known is None:
                    return {"status": "unavailable", "code": getattr(error, "code", "invalid_descriptor")}
        installed = self._installed()
        for product in _themes(known).values():
            self._keep_channel(product, installed)
        return {
            "status": "published",
            "linked": self._connect.linked,
            "themes": [self._describe(product, installed) for product in _themes(known).values()],
        }

    def diagnostics(self) -> dict[str, object]:
        """From memory and settings alone; never the session or anything about the account."""
        known = self._newest.get()
        products = _themes(known) if known else {}
        with self._lock:
            read_at, failure = self._read_at, self._failure
        installed, answers, kept = self._installed(), self._record.read(), self._keeps.diagnostics()
        return {
            "listed": known is not None,
            "revision": known.revision if known else None,
            "read_ago_s": None if read_at is None else max(0, int(self._clock() - read_at)),
            "failure": failure,
            "linked": self._connect.linked,
            "themes": {
                theme: {
                    "chosen": self._choices.get(theme),
                    "installed": installed.get(product.css_loader_name or ""),
                    **answers.get(theme, {}),
                    **({"keeps": kept[theme]} if theme in kept else {}),
                }
                for theme, product in products.items()
            },
        }

    def _listed(self, theme_id: str) -> Product | None:
        known = self._newest.get()
        return _themes(known).get(theme_id) if known else None

    def lists(self, theme_id: str) -> bool:
        """The signed list decides for the themes it names; the others keep coming from the catalog and the early list."""
        return not self._newest.readable or self._listed(theme_id) is not None

    def accepts(self, theme_id: str, size: int, sha256: str) -> bool:
        if not self._newest.readable:
            return False
        product = self._listed(theme_id)
        return product is None or any(
            (build.artifacts["any"].size, build.artifacts["any"].sha256) == (size, sha256)
            for build in product.builds.values()
        )

    def choose(self, theme_id: str, channel: str) -> None:
        self._choices.set(theme_id, channel)

    def access(self, theme_id: str) -> str:
        def ask() -> str:
            answer: Answer = self._connect.access(theme_id)
            self._keeps.noted(theme_id, answer)
            return answer.access

        return self._noted(theme_id, ask)

    def review(self, *, now: bool = False) -> bool:
        """Asks about the early builds that have no stable one to go back to. True when something may have changed."""
        known = self._newest.get()
        if known is None:
            return False
        if self._connect.unlinked:
            self._keeps.unlinked()
            return True
        installed, asked = self._installed(), False
        for product in _themes(known).values():
            version = installed.get(product.css_loader_name or "")
            if STABLE in product.channels or version is None or not (now or self._keeps.due(product.id, _REVIEW_SECONDS)):
                continue
            try:
                self.access(product.id)
            except ConnectError as error:
                if error.code != "unlinked":
                    return asked
            asked = True
        return asked

    def _noted(self, theme_id: str, ask: Callable[[], str]) -> str:
        try:
            answer = ask()
        except ConnectError as error:
            self._record.note(theme_id, error.code, error.reference)
            if error.code == "unlinked":
                self._keeps.unlinked()
            raise
        self._record.note(theme_id, answer, self._connect.reference)
        return answer

    def prepare_install(
        self, theme_id: str, expected_version: str, themes_root: str | Path, receipts_path: str | Path
    ) -> tuple[dict[str, object], bool]:
        """The prepared install, and whether it is an early build. Decided from what is published right now."""
        try:
            product = _themes(self._fetch()).get(theme_id)
        except ThemeTransportError as error:
            product = self._listed(theme_id)
            # The list was signed by us and the copy is checked against it, so this one needs no connection.
            if product is None or expected_version != self._kept(product) or self._copy(product, expected_version) is None:
                raise ThemeRemoteError(error.code, "Release list is unavailable") from error
        except ThemeContractError as error:
            raise ThemeRemoteError("invalid_descriptor", "Release list is invalid") from error
        if product is None:
            raise ThemeRemoteError("unsupported_theme", "Theme is not in the release list")
        offer = self._offer(product, self._installed())
        build = offer.build
        if expected_version == self._kept(product) and not (build and build.version == expected_version):
            # Theirs already: neither the channel nor what is new has a say.
            build = product.builds[expected_version]
            if not _runtime_meets(self._panel_version(), build.minimum_panel):
                raise ThemeRemoteError("incompatible_panel", "Theme needs a newer Panel")
        elif offer.action == "needs_panel":
            raise ThemeRemoteError("incompatible_panel", "Theme needs a newer Panel")
        elif build is None or offer.action not in _INSTALLABLE or build.version != expected_version:
            raise ThemeRemoteError("publication_changed", "The offered version changed after confirmation")
        artifact = build.artifacts["any"]

        def download(archive: Path) -> None:
            path = f"themes/v1/{product.id}/{build.version}/theme.zip"
            try:
                if build.public:
                    self._transport.download_artifact(
                        path, archive, expected_size=artifact.size, expected_sha256=artifact.sha256
                    )
                elif build.version == self._kept(product) and (copy := self._copy(product, build.version)) is not None:
                    archive.write_bytes(copy)
                else:
                    self._connected_download(product, build, archive)
            except (ThemeTransportError, ConnectError) as error:
                raise ThemeRemoteError(error.code, "Theme download failed") from error

        descriptor = {
            "schemaVersion": 1,
            "id": product.id,
            "cssLoaderName": product.css_loader_name,
            "version": build.version,
            "artifact": {"file": "theme.zip", "size": artifact.size, "sha256": artifact.sha256},
        }
        return self._remote.prepare_download(descriptor, download, themes_root, receipts_path), not build.public

    def _connected_download(self, product: Product, build: Build, archive: Path) -> None:
        artifact = build.artifacts["any"]
        kept = build.version == self._kept(product)
        self._noted(product.id, lambda: self._connect.download(
            product.id, build.version, "any", archive, size=artifact.size, sha256=artifact.sha256
        ) or ("kept" if kept else "granted"))
        self._keeps.delivered(product.id, build.version, archive)

    def _kept(self, product: Product) -> str | None:
        version = self._keeps.version(product.id)
        return version if version in product.builds and not product.builds[version].public else None

    def _offered_again(self, product: Product) -> str | None:
        version = self._kept(product)
        return version if version and (self._connect.linked or self._keeps.has_copy(product.id, version)) else None

    def _copy(self, product: Product, version: str) -> bytes | None:
        artifact = product.builds[version].artifacts["any"]
        return self._keeps.copy(product.id, version, artifact.size, artifact.sha256)

    def start_link(self, device_name: str) -> dict[str, object]:
        """The secret half of the code stays here; the screen only gets what the person has to see."""
        link = self._connect.start_link(device_name)
        now = self._clock()
        with self._lock:
            # A screen that vanished without a word leaves its code behind.
            self._links = {code: wait for code, wait in self._links.items() if now - wait.since < _LINK_KEPT_SECONDS}
            self._links[link.user_code] = _LinkWait(link, now)
        return {"userCode": link.user_code, "url": link.url, "expiresIn": link.expires_in, "interval": link.interval}

    def finish_link(self, user_code: str) -> bool:
        with self._lock:
            wait = self._links.get(user_code)
            if wait is None:
                raise ConnectError("expired")
            wait.checks += 1
        done = self._connect.finish_link(wait.link, lambda: self._links.get(user_code) is wait)
        if done:
            with self._lock:
                self._links.pop(user_code, None)
        return done

    def cancel_link(self, reason: str, user_code: str) -> dict[str, object] | None:
        """How the wait for this code ended, the first time it is told. None when nothing was waiting for it."""
        with self._lock:
            wait = self._links.pop(user_code, None)
        if wait is None:
            return None
        self._connect.end_link(wait.link, reason)
        return {"reason": reason, "seconds": round(self._clock() - wait.since), "checks": wait.checks}

    def close_pending(self) -> None:
        self._connect.close_pending()

    def unlink(self) -> None:
        # The month may have been completed since the last answer, and nobody can ask afterwards.
        self.review(now=True)
        self._connect.unlink()
        self._record.unlinked()
        self._keeps.unlinked()

    def _fetch(self) -> ReleaseList:
        try:
            known = self._newest.offer(self._transport.fetch_metadata(RELEASES_PATH, maximum=MAX_SIGNED_LIST_BYTES))
        except (ThemeTransportError, ThemeContractError) as error:
            with self._lock:
                self._failed_at = self._clock()
                self._failure = getattr(error, "code", None) or str(error)
            raise
        with self._lock:
            self._read_at, self._failed_at, self._failure = self._clock(), None, None
        return known

    def _keep_channel(self, product: Product, installed: Mapping[str, str]) -> None:
        """Whoever came to early before there were channels stays in it once that build is the stable one."""
        if STABLE not in product.channels or self._choices.get(product.id) is not None:
            return
        if current_channel(product, None, installed.get(product.css_loader_name or "")) == EARLY:
            try:
                self._choices.set(product.id, EARLY)
            except OSError:
                pass  # Worked out again the next time.

    def _hold(self, product: Product, version: str | None) -> dict[str, str] | None:
        """With a stable version to go back to there is nothing to turn off."""
        reason = None if STABLE in product.channels else self._keeps.hold(product.id, version, unlinked=self._connect.unlinked)
        return {"version": version, "reason": reason} if version and reason else None

    def _offer(self, product: Product, installed: Mapping[str, str]) -> Offer:
        return resolve_offer(
            product,
            saved=self._choices.get(product.id),
            installed=installed.get(product.css_loader_name or ""),
            panel_meets=lambda minimum: _runtime_meets(self._panel_version(), minimum),
        )

    def _describe(self, product: Product, installed: Mapping[str, str]) -> dict[str, object]:
        offer = self._offer(product, installed)
        published = product.builds[product.channels.get(offer.channel) or product.channels[STABLE]]
        return {
            "catalogId": product.id,
            "channel": offer.channel,
            "versions": dict(product.channels),
            "action": offer.action,
            "version": offer.build.version if offer.build else None,
            "source": offer.source,
            "notes": dict(published.notes),
            "kept": self._offered_again(product),
            "hold": self._hold(product, installed.get(product.css_loader_name or "")),
            "theme": {
                "cssLoaderName": product.css_loader_name,
                "displayName": dict(product.display_name),
                "description": dict(product.description),
                "author": product.author,
                "tags": list(product.tags),
                # What is already installed can be turned on even when the next build needs a newer Panel.
                "compatibility": "incompatible-panel"
                if offer.action == "needs_panel" and product.css_loader_name not in installed
                else "compatible",
                **({"exclusiveGroup": product.exclusive_group} if product.exclusive_group else {}),
            },
        }
