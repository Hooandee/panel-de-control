from __future__ import annotations

import json
from pathlib import Path

import pytest

import theme_remote
from release_channels import MAX_RELEASE_LIST_BYTES, ChannelChoices, current_channel, parse_release_list, resolve_offer
from theme_remote_contract import ThemeContractError

CONTRACT = Path(__file__).parent.parent / "shared/contracts/channels"
PAGES = "https://hooandee.github.io/panel-de-control"
CASES = json.loads((CONTRACT / "channel-cases.json").read_text())


def published() -> dict:
    return json.loads((CONTRACT / "releases.json").read_text())


def parse(document: object):
    return parse_release_list(json.dumps(document).encode(), PAGES).products


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: case["name"])
def test_offers_what_the_contract_says(case) -> None:
    offer = resolve_offer(
        parse(published())[case["product"]],
        saved=case["saved"],
        installed=case["installed"],
        panel_meets=lambda minimum: theme_remote._runtime_meets(CASES["panel"], minimum),
    )
    actual = {"channel": offer.channel, "action": offer.action}
    if offer.build is not None:
        actual["version"] = offer.build.version
    if offer.source is not None:
        actual["source"] = offer.source
    assert actual == case["expected"]


def test_a_theme_that_did_not_come_from_us_is_left_alone() -> None:
    product = parse(published())["both-channels"]
    assert resolve_offer(product, saved=None, installed="v3-custom", panel_meets=lambda _: True).action == "none"


def test_the_list_can_grow_without_breaking_this_version() -> None:
    document = published()
    document["signedAt"] = "later"
    document["products"][0]["badge"] = {"new": True}
    document["products"][0]["displayName"]["fr"] = "Nouveau"
    document["products"][0]["releases"][0]["artifacts"]["android"] = {"anything": 1}
    document["products"].append({"id": "future", "kind": "launcher"})
    assert set(parse(document)) == {product["id"] for product in published()["products"]}


@pytest.mark.parametrize(
    "spoil",
    [
        lambda build: build["artifacts"]["any"].update(url="https://evil.test/theme.zip"),
        lambda build: build["artifacts"]["any"].update(sha256="A" * 64),
        lambda build: build["artifacts"]["any"].update(size=0),
        lambda build: build.update(version="9" * 5000 + ".0.0"),
        lambda build: build.update(access="early"),
    ],
)
def test_a_product_that_cannot_be_trusted_is_left_out_alone(spoil) -> None:
    document = published()
    spoil(document["products"][2]["releases"][0])
    assert "stable-only" not in parse(document)
    assert "both-channels" in parse(document)


@pytest.mark.parametrize("tail", ["../../../../evil/app/releases/download/v1/a.zip", "v1/%2e%2e/a.zip", "v1/a.zip?x=1", "v1/a.zip#x", "a.zip"])
def test_an_app_address_cannot_leave_our_releases(tail) -> None:
    def with_address(tail: str):
        document = published()
        app = {**document["products"][2], "id": "panel", "kind": "app"}
        build = app["releases"][0]
        address = "https://github.com/Hooandee/panel-de-control/releases/download/" + tail
        build["artifacts"] = {"linux": {**build["artifacts"]["any"], "url": address}}
        return parse({**document, "products": [app]})

    assert "panel" in with_address("v0.120.0/panel-de-control.zip")
    assert "panel" not in with_address(tail)


def test_an_early_build_never_brings_an_address() -> None:
    document = published()
    document["products"][0]["releases"][0]["artifacts"]["any"]["url"] = "https://evil.test/theme.zip"
    assert parse(document)["both-channels"].builds["1.1.0"].artifacts["any"].url is None


@pytest.mark.parametrize("change", [{"schemaVersion": 3}, {"products": None}])
def test_an_unknown_list_is_refused(change) -> None:
    with pytest.raises(ThemeContractError):
        parse({**published(), **change})
    with pytest.raises(ThemeContractError):
        parse_release_list(b" " * (MAX_RELEASE_LIST_BYTES + 1), PAGES)


def test_the_choice_is_kept_and_survives_a_promotion(tmp_path) -> None:
    choices = ChannelChoices(tmp_path / "channels.json")
    promoted = parse(published())["just-promoted"]
    assert choices.get("just-promoted") is None
    choices.set("just-promoted", "early")
    again = ChannelChoices(tmp_path / "channels.json")
    assert current_channel(promoted, again.get("just-promoted"), "1.1.0") == "early"
    with pytest.raises(ValueError):
        choices.set("just-promoted", "beta")


@pytest.mark.parametrize("content", ["", "[]", "{", '{"a-theme": "beta", "Bad Id": "early"}'])
def test_a_damaged_choices_file_counts_as_nothing_chosen(tmp_path, content) -> None:
    path = tmp_path / "channels.json"
    path.write_text(content)
    choices = ChannelChoices(path)
    assert choices.get("a-theme") is None
    choices.set("a-theme", "early")
    assert choices.get("a-theme") == "early"
