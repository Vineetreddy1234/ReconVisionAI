"""Similar-username discovery on GitHub and face matching of profile photos against uploaded images."""

import asyncio
from collections.abc import Iterator
from urllib.parse import quote

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import seed_sources
from app.main import app
from app.osint.connectors.github import GitHubConnector
from app.osint.engine import get_osint_engine
from tests.conftest import API, AuthHeaders
from tests.image_fixtures import blank_image, face_jpeg
from tests.osint_fakes import FakeWeb, json_response
from tests.test_embedding import requires_sface


def search_url(username: str, per_page: int) -> str:
    return f"https://api.github.com/search/users?q={quote(f'{username} in:login', safe='')}&per_page={per_page}"


def avatar_url(account_id: int) -> str:
    return f"https://avatars.githubusercontent.com/u/{account_id}?s=256&v=4"


def photo(data: bytes) -> httpx.Response:
    return httpx.Response(200, content=data, headers={"content-type": "image/jpeg"})


@pytest.fixture
def similar(monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr(get_settings(), "github_similar_limit", 20)
    return 20


def route_daman(web: FakeWeb, exact_photo: bytes, similar_photo: bytes) -> None:
    web.route(
        "https://api.github.com/users/daman",
        json_response(200, {"login": "daman", "id": 1, "name": "Daman", "avatar_url": "https://avatars.githubusercontent.com/u/1?v=4"}),
    )
    web.route(
        search_url("daman", 20),
        json_response(200, {"items": [{"login": "Daman", "id": 1}, {"login": "daman117", "id": 2}, {"login": "damanpreet", "id": 3}]}),
    )
    web.route(avatar_url(1), photo(exact_photo))
    web.route(avatar_url(2), photo(similar_photo))
    web.route(avatar_url(3), httpx.Response(404))  # a photo that can't be fetched


# --- Connector ---------------------------------------------------------------------------------------


def discover(web: FakeWeb, username: str):
    async def run():
        async with web.client() as client:
            return await GitHubConnector().discover_username(username, web.fetcher(client))

    return asyncio.run(run())


def test_exact_and_similar_accounts_with_photos(similar: int) -> None:
    web = FakeWeb()
    route_daman(web, b"exact-photo", b"similar-photo")
    found = discover(web, "daman")
    assert [(c.username, c.discovery_method) for c in found] == [
        ("daman", "github_users_api"),  # the exact account, listed once even though search returns it too
        ("daman117", "github_user_search"),
        ("damanpreet", "github_user_search"),
    ]
    assert [c.photo for c in found] == [b"exact-photo", b"similar-photo", None]
    assert web.unrouted == []


def test_search_failure_keeps_the_exact_account(similar: int) -> None:
    web = FakeWeb()
    web.route("https://api.github.com/users/daman", json_response(200, {"login": "daman"}))
    web.route(search_url("daman", 20), json_response(403, {}, {"x-ratelimit-remaining": "0"}))
    assert [c.username for c in discover(web, "daman")] == ["daman"]


def test_similar_accounts_found_even_without_an_exact_one(similar: int) -> None:
    web = FakeWeb()
    web.route("https://api.github.com/users/daman", httpx.Response(404))
    web.route(search_url("daman", 21), json_response(200, {"items": [{"login": "daman117"}]}))
    assert [(c.username, c.discovery_method) for c in discover(web, "daman")] == [("daman117", "github_user_search")]


def test_token_is_sent_to_the_api_only(monkeypatch: pytest.MonkeyPatch, similar: int) -> None:
    monkeypatch.setattr(get_settings(), "github_token", "ghp_test")
    web = FakeWeb()
    route_daman(web, b"a", b"b")
    discover(web, "daman")
    for request in web.requests:
        expected = "Bearer ghp_test" if request.url.host == "api.github.com" else None
        assert request.headers.get("authorization") == expected, request.url


# --- Through the API ---------------------------------------------------------------------------------


@pytest.fixture
def web(db: Session) -> Iterator[FakeWeb]:
    seed_sources(db)
    fake = FakeWeb()
    app.dependency_overrides[get_osint_engine] = lambda: fake.engine(enabled=["github"])
    yield fake
    app.dependency_overrides.pop(get_osint_engine, None)


def profile_types(client: TestClient, url: str, headers: AuthHeaders) -> dict[str, str]:
    return {p["username"]: p["match_type"] for p in client.get(f"{url}/profiles", headers=headers).json()["items"]}


def run_matching(client: TestClient, url: str, headers: AuthHeaders) -> tuple[dict[str, list[tuple]], dict]:
    """POST /profile-matches -> ({image file name: [(username, reason)] of the matches}, body)."""
    response = client.post(f"{url}/profile-matches", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    return {
        i["file_name"]: [(p["username"], p["reason"]) for p in i["profiles"] if p["result"] == "MATCH"] for i in body["images"]
    }, body


def results(body: dict, file_name: str) -> list[tuple[str, str]]:
    """Every profile listed for one image, in order: (username, result)."""
    image = next(i for i in body["images"] if i["file_name"] == file_name)
    return [(p["username"], p["result"]) for p in image["profiles"]]


def new_case(client: TestClient, headers: AuthHeaders) -> str:
    url = f"{API}/investigations/{client.post(f'{API}/investigations', json={'name': 'Match'}, headers=headers).json()['id']}"
    client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": "daman"}, headers=headers)
    return url


def upload(client: TestClient, url: str, headers: AuthHeaders, data: bytes, name: str) -> None:
    response = client.post(f"{url}/images", files={"file": (name, data, "image/jpeg")}, headers=headers)
    assert response.status_code == 201, response.text


def identicon(cells: list[tuple[int, int]], colour: tuple[int, int, int], size: int = 420, fmt: str = "PNG") -> bytes:
    """A GitHub-style default picture: coloured blocks on a light grey 5x5 grid, no face."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (size, size), (240, 240, 240))
    draw, cell = ImageDraw.Draw(image), size // 6
    for col, row in cells:
        left, top = cell // 2 + col * cell, cell // 2 + row * cell
        draw.rectangle([left, top, left + cell - 1, top + cell - 1], fill=colour)
    buffer = BytesIO()
    image.save(buffer, fmt, **({"quality": 85} if fmt == "JPEG" else {}))
    return buffer.getvalue()


PATTERN = [(2, 0), (0, 1), (1, 1), (3, 1), (4, 1), (0, 2), (2, 2), (4, 2), (1, 3), (2, 3), (3, 3)]
OTHER_PATTERN = [(0, 0), (4, 0), (1, 1), (3, 1), (2, 2), (1, 3), (3, 3), (0, 4), (4, 4)]


@requires_sface
def test_matching_finds_the_profile_with_the_same_face(
    client: TestClient, web: FakeWeb, similar: int, user_a: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = new_case(client, user_a)
    route_daman(web, exact_photo=face_jpeg(1), similar_photo=blank_image("JPEG"))
    assert client.post(f"{url}/discover", headers=user_a).status_code == 200
    assert profile_types(client, url, user_a) == {"daman": "EXACT", "daman117": "SIMILAR", "damanpreet": "SIMILAR"}

    matches, body = run_matching(client, url, user_a)
    assert matches == {} and body["profiles_compared"] == 1  # nothing uploaded; daman117 blank, damanpreet no photo

    upload(client, url, user_a, face_jpeg(2), "group.jpg")  # another picture containing the same face
    matches, body = run_matching(client, url, user_a)
    assert matches == {"group.jpg": [("daman", "FACE")]}
    # Every found account is listed for the image, matches first, with its details.
    assert results(body, "group.jpg") == [("daman", "MATCH"), ("daman117", "NOT_COMPARED"), ("damanpreet", "NOT_COMPARED")]
    first = body["images"][0]["profiles"][0]
    assert first["score"] > 0.8
    assert (first["match_type"], first["display_name"], first["searched_username"]) == ("EXACT", "Daman", "daman")

    monkeypatch.setattr(get_settings(), "face_match_threshold", 1.01)  # below the threshold: no match
    assert run_matching(client, url, user_a)[0] == {"group.jpg": []}


def test_matching_finds_the_profile_with_the_same_picture(
    client: TestClient, web: FakeWeb, similar: int, user_a: AuthHeaders
) -> None:
    url = new_case(client, user_a)
    green = (126, 209, 178)
    route_daman(web, exact_photo=identicon(PATTERN, green, 256), similar_photo=identicon(OTHER_PATTERN, green, 256))
    assert client.post(f"{url}/discover", headers=user_a).status_code == 200

    # The exact account's default picture, saved at another size and as JPEG; plus an unrelated image.
    upload(client, url, user_a, identicon(PATTERN, green, 420, "JPEG"), "pattern.jpg")
    upload(client, url, user_a, identicon(PATTERN, (214, 120, 160), 420, "JPEG"), "pink.jpg")
    matches, _ = run_matching(client, url, user_a)
    assert matches == {"pattern.jpg": [("daman", "SAME_PICTURE")], "pink.jpg": []}


def test_matching_is_owner_only(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    url = new_case(client, user_a)
    assert client.post(f"{url}/profile-matches", headers=user_b).status_code == 404


def test_same_shape_in_another_colour_is_not_the_same_picture() -> None:
    from app.cv.picture_hash import picture_hash, same_picture

    green = picture_hash(identicon(PATTERN, (126, 209, 178)))
    assert same_picture(green, picture_hash(identicon(PATTERN, (126, 209, 178), 256, "JPEG")))
    assert not same_picture(green, picture_hash(identicon(PATTERN, (214, 120, 160))))
    assert not same_picture(green, picture_hash(identicon(OTHER_PATTERN, (126, 209, 178))))
    assert picture_hash(blank_image("PNG")) is None  # too plain to fingerprint


def test_at_most_the_limit_in_total_including_the_exact_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "github_similar_limit", 3)
    web = FakeWeb()
    web.route("https://api.github.com/users/daman", json_response(200, {"login": "daman"}))
    items = [{"login": f"daman{n}"} for n in range(10)]
    web.route(search_url("daman", 3), json_response(200, {"items": items}))  # 2 slots left -> asks for 3
    assert [c.username for c in discover(web, "daman")] == ["daman", "daman0", "daman1"]
