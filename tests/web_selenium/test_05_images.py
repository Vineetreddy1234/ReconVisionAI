"""Images & Faces"""

import pytest

from e2e_common.api import create_investigation, unique
from helpers import SLOW, App, api_register


@pytest.fixture
def case(app: App, servers):  # noqa: ANN201
    account = api_register(servers, "images")
    investigation = create_investigation(servers, account, unique("Images"))
    app.sign_in(account.email, account.password)
    app.open_investigation(investigation["id"], "images")
    return account, investigation


def test_empty_images_tab(app: App, case, step) -> None:
    """With no images: the upload area and an empty list, and no profile matching yet"""
    app.see("Drop an image here, or click to choose a file")
    app.see("JPEG, PNG or WebP. Only upload images you are authorized to analyse.")
    app.see("No images uploaded yet.")
    assert not app.sees("Match with discovered profiles", timeout=1)


def test_upload_view_and_delete_an_image(app: App, case, pattern_image, step) -> None:
    """Upload a picture, open its face results, then delete it"""
    step("Upload a synthetic PNG (no people in it)")
    app.upload(pattern_image)
    app.see(f"Uploaded {pattern_image.name}", timeout=SLOW)
    app.see("No faces detected in this image.")
    card = app.find(f"//article[@aria-label='Image {pattern_image.name}']", "the uploaded image card")
    app.see("No faces detected", scope=card)

    step("View faces opens the viewer (only when asked)")
    app.click("View faces", scope=card)
    viewer = app.find(f"//section[@aria-label='Face results for {pattern_image.name}']", "the face viewer")
    app.see("No faces detected in this image.", scope=viewer)
    app.click("Close image")
    app.gone(f"Face results for {pattern_image.name}")

    step("Profile matching is offered once an image exists")
    app.see("Match with discovered profiles")
    app.click("Find matching profiles")
    app.see("No accounts found yet.", timeout=SLOW)

    step("Delete the image and confirm")
    app.click(f"Delete {pattern_image.name}")
    app.see("Delete image?", scope=app.dialog())
    app.confirm("Delete image")
    app.see("No images uploaded yet.")


def test_the_same_image_twice_is_flagged(app: App, case, pattern_image, step) -> None:
    """Uploading the same file twice is reported as already uploaded"""
    app.upload(pattern_image)
    app.see(f"Uploaded {pattern_image.name}", timeout=SLOW)
    step("Upload the same file again")
    app.upload(pattern_image)
    app.see("Image already uploaded", timeout=SLOW)


def test_a_face_photo_is_detected(app: App, case, face_image, step) -> None:
    """An authorized face photo shows detected face boxes (needs E2E_FACE_IMAGE)"""
    app.upload(face_image)
    app.see(f"Uploaded {face_image.name}", timeout=SLOW)
    app.see("detected", timeout=SLOW)
    card = app.find(f"//article[@aria-label='Image {face_image.name}']", "the uploaded image card")
    app.click("View faces", scope=card)
    app.find("//*[@data-testid='face-box']", "a face box on the image")
    app.find("//table[@aria-label='Detected faces']", "the detected faces table")
