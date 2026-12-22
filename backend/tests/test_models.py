import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models import (
    Correlation,
    CorrelationType,
    Embedding,
    EmbeddingStatus,
    Evidence,
    EvidenceType,
    Face,
    Image,
    ImageSourceType,
    InputType,
    Investigation,
    InvestigationInput,
    InvestigationStatus,
    Profile,
    ReviewStatus,
    Report,
    ReportStatus,
    ReportType,
    SimilarityResult,
    Source,
    TimelineEvent,
    TimelineEventType,
    User,
)

SHA = "a" * 64


def make_image(investigation: Investigation | None, sha256: str = SHA, **overrides: object) -> Image:
    fields: dict[str, object] = {
        "investigation": investigation,
        "file_name": "photo.jpg",
        "file_path": f"uploads/{sha256}.jpg",
        "mime_type": "image/jpeg",
        "sha256": sha256,
        "width": 640,
        "height": 480,
        "file_size": 1024,
        "source_type": ImageSourceType.UPLOADED,
    }
    return Image(**(fields | overrides))


def make_face(image: Image, index: int = 0) -> Face:
    return Face(image=image, face_index=index, x=10, y=20, width=100, height=120, quality_score=0.9)


def assert_rejected(db: Session, obj: object) -> None:
    db.add(obj)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# --- Users ---------------------------------------------------------------------------------------


def test_create_user(db: Session, user: User) -> None:
    stored = db.scalars(select(User)).one()
    assert stored.email == "analyst@example.com"
    assert stored.is_active is True
    assert stored.created_at is not None and stored.updated_at is not None


def test_user_email_is_unique(db: Session, user: User) -> None:
    assert_rejected(db, User(email="analyst@example.com", password_hash="x"))


def test_user_has_no_plain_password_column() -> None:
    assert "password" not in User.__table__.columns
    assert "password_hash" in User.__table__.columns


# --- Investigations ------------------------------------------------------------------------------


def test_create_investigation_defaults_to_draft(investigation: Investigation) -> None:
    assert investigation.status is InvestigationStatus.DRAFT
    assert investigation.completed_at is None


def test_user_to_investigation_relationship(db: Session, user: User) -> None:
    db.add_all([Investigation(owner=user, name="Case A"), Investigation(owner=user, name="Case B")])
    db.commit()
    db.refresh(user)
    assert sorted(i.name for i in user.investigations) == ["Case A", "Case B"]
    assert all(i.owner_id == user.id for i in user.investigations)


def test_investigation_status_is_constrained(db: Session, investigation: Investigation) -> None:
    with pytest.raises(IntegrityError):
        db.execute(text("UPDATE investigations SET status = 'BOGUS' WHERE id = :id"), {"id": investigation.id})
    db.rollback()


def test_investigation_requires_name(db: Session, user: User) -> None:
    assert_rejected(db, Investigation(owner=user, name=None))


def test_user_with_investigations_cannot_be_deleted(db: Session, user: User, investigation: Investigation) -> None:
    with pytest.raises(IntegrityError):
        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db.rollback()


# --- Investigation inputs ------------------------------------------------------------------------


def test_create_username_input(db: Session, investigation: Investigation) -> None:
    investigation.inputs.append(
        InvestigationInput(input_type=InputType.USERNAME, input_value="octocat", metadata_={"note": "seed"})
    )
    db.commit()
    stored = db.scalars(select(InvestigationInput)).one()
    assert stored.investigation_id == investigation.id
    assert stored.input_value == "octocat"
    assert stored.metadata_ == {"note": "seed"}


def test_image_input_must_reference_image_record(db: Session, investigation: Investigation) -> None:
    assert_rejected(
        db, InvestigationInput(investigation=investigation, input_type=InputType.IMAGE, input_value="photo.jpg")
    )
    image = make_image(investigation)
    db.add(InvestigationInput(investigation=investigation, input_type=InputType.IMAGE, input_value="photo.jpg", image=image))
    db.commit()
    assert investigation.inputs[0].image is image


# --- Sources & profiles --------------------------------------------------------------------------


def test_create_and_query_source(db: Session, source: Source) -> None:
    stored = db.scalars(select(Source).where(Source.name == "GitHub")).one()
    assert stored.base_url == "https://github.com"
    assert stored.is_active is True


def test_source_name_is_unique(db: Session, source: Source) -> None:
    assert_rejected(db, Source(name="GitHub", source_type=source.source_type))


def test_profile_attaches_to_investigation_and_source(
    db: Session, investigation: Investigation, source: Source
) -> None:
    profile = Profile(
        investigation=investigation,
        source=source,
        username="octocat",
        profile_url="https://github.com/octocat",
        metadata_={"public_repos": 8},
    )
    db.add(profile)
    db.commit()
    db.refresh(investigation)
    db.refresh(source)
    assert investigation.profiles == [profile]
    assert source.profiles == [profile]
    assert profile.discovered_at is not None


def test_duplicate_profile_in_same_investigation_rejected(
    db: Session, investigation: Investigation, source: Source
) -> None:
    url = "https://github.com/octocat"
    db.add(Profile(investigation=investigation, source=source, username="octocat", profile_url=url))
    db.commit()
    assert_rejected(db, Profile(investigation=investigation, source=source, username="octocat", profile_url=url))


# --- Images, faces, embeddings -------------------------------------------------------------------


def test_image_and_face_records(db: Session, investigation: Investigation) -> None:
    image = make_image(investigation)
    faces = [make_face(image, 0), make_face(image, 1)]
    db.add(image)
    db.commit()
    db.refresh(image)
    assert [f.face_index for f in image.faces] == [0, 1]
    assert all(f.image is image for f in faces)
    assert investigation.images == [image]


def test_image_sha256_must_be_64_chars(db: Session, investigation: Investigation) -> None:
    assert_rejected(db, make_image(investigation, sha256="abc"))


def test_uploaded_image_must_belong_to_investigation(db: Session) -> None:
    assert_rejected(db, make_image(None))
    db.add(make_image(None, source_type=ImageSourceType.AUTHORIZED_DATASET))
    db.commit()


def test_face_box_and_quality_constrained(db: Session, investigation: Investigation) -> None:
    image = make_image(investigation)
    db.add(image)
    db.commit()
    assert_rejected(db, Face(image=image, face_index=0, x=0, y=0, width=0, height=10))
    assert_rejected(db, Face(image=image, face_index=0, x=0, y=0, width=10, height=10, quality_score=1.5))


def test_embedding_references_face(db: Session, investigation: Investigation) -> None:
    face = make_face(make_image(investigation))
    embedding = Embedding(
        face=face, model_name="arcface", model_version="1.0", dimension=4, status=EmbeddingStatus.READY, vector=b"\x00" * 16
    )
    db.add(embedding)
    db.commit()
    assert face.embeddings == [embedding]
    assert_rejected(
        db, Embedding(face=face, model_name="arcface", model_version="2.0", dimension=0, status=EmbeddingStatus.FAILED)
    )


def test_deleting_image_cascades_to_faces_and_embeddings(db: Session, investigation: Investigation) -> None:
    face = make_face(make_image(investigation))
    db.add(Embedding(face=face, model_name="m", model_version="1", dimension=1, status=EmbeddingStatus.READY, vector=b"\x00" * 4))
    db.commit()
    db.delete(face.image)
    db.commit()
    assert db.scalars(select(Face)).all() == []
    assert db.scalars(select(Embedding)).all() == []


# --- Similarity ----------------------------------------------------------------------------------


def test_similarity_result_links_two_faces(db: Session, investigation: Investigation) -> None:
    reference = make_face(make_image(investigation, "a" * 64))
    candidate = make_face(make_image(investigation, "b" * 64))
    result = SimilarityResult(
        investigation=investigation,
        reference_face=reference,
        candidate_face=candidate,
        similarity_score=0.82,
        distance=0.18,
        model_name="arcface",
    )
    db.add(result)
    db.commit()
    assert investigation.similarity_results == [result]
    assert result.reference_face_id != result.candidate_face_id


def test_similarity_constraints(db: Session, investigation: Investigation) -> None:
    face = make_face(make_image(investigation))
    other = make_face(make_image(investigation, "b" * 64))
    db.add_all([face, other])
    db.commit()
    common = {"investigation": investigation, "model_name": "m"}
    assert_rejected(db, SimilarityResult(reference_face=face, candidate_face=face, similarity_score=0.5, **common))
    assert_rejected(db, SimilarityResult(reference_face=face, candidate_face=other, similarity_score=1.2, **common))


# --- Evidence, correlations, timeline, reports ---------------------------------------------------


def test_create_evidence_attached_to_investigation(db: Session, investigation: Investigation, source: Source) -> None:
    profile = Profile(investigation=investigation, source=source, username="octocat", profile_url="https://github.com/octocat")
    db.add(profile)
    db.flush()
    evidence = Evidence(
        investigation=investigation,
        source=source,
        evidence_type=EvidenceType.PROFILE,
        profile_id=profile.id,
        title="GitHub profile",
        url="https://github.com/octocat",
        observed_at=utc_now(),
    )
    db.add(evidence)
    db.commit()
    assert investigation.evidence == [evidence]
    assert source.evidence == [evidence]
    assert evidence.status is ReviewStatus.UNREVIEWED and evidence.subject == ("profile_id", profile.id)


def test_create_correlation(db: Session, investigation: Investigation, source: Source) -> None:
    profiles = [
        Profile(investigation=investigation, source=source, username=name, profile_url=f"https://github.com/{name}")
        for name in ("a", "b")
    ]
    db.add_all(profiles)
    db.flush()
    a, b = (
        Evidence(investigation=investigation, evidence_type=EvidenceType.PROFILE, profile_id=p.id, title=p.username, observed_at=utc_now())
        for p in profiles
    )
    db.add_all([a, b])
    db.flush()
    common = {"investigation": investigation, "correlation_type": CorrelationType.SHARED_ATTRIBUTE, "explanation": "x"}
    correlation = Correlation(**common, evidence_a_id=a.id, evidence_b_id=b.id, strength=0.4)
    db.add(correlation)
    db.commit()
    assert investigation.correlations == [correlation] and correlation.status is ReviewStatus.UNREVIEWED
    assert (correlation.evidence_a, correlation.evidence_b) == (a, b)
    assert_rejected(db, Correlation(**common, evidence_a_id=a.id, evidence_b_id=b.id, strength=0.5))  # duplicate
    assert_rejected(db, Correlation(**common, evidence_a_id=a.id, evidence_b_id=a.id, strength=0.5))  # self
    assert_rejected(db, Correlation(**common, evidence_a_id=b.id, evidence_b_id=a.id, strength=1.5))  # range


def test_create_timeline_event(db: Session, investigation: Investigation) -> None:
    event = TimelineEvent(
        investigation=investigation, event_type=TimelineEventType.INVESTIGATION_CREATED, event_key="INVESTIGATION_CREATED",
        title="Created", occurred_at=utc_now(),
    )
    db.add(event)
    db.commit()
    assert investigation.timeline_events == [event] and event.entity is None
    duplicate = TimelineEvent(investigation=investigation, event_type=TimelineEventType.INVESTIGATION_CREATED,
                              event_key="INVESTIGATION_CREATED", title="Again", occurred_at=utc_now())  # fmt: skip
    assert_rejected(db, duplicate)  # event keys are unique per investigation


def test_create_report_record(db: Session, investigation: Investigation) -> None:
    report = Report(investigation=investigation, report_type=ReportType.PDF)
    db.add(report)
    db.commit()
    assert report.status is ReportStatus.PENDING
    assert investigation.reports == [report]


def test_completed_report_requires_file(db: Session, investigation: Investigation) -> None:
    assert_rejected(db, Report(investigation=investigation, report_type=ReportType.CSV, status=ReportStatus.COMPLETED))


# --- Ownership cascade ---------------------------------------------------------------------------


OWNED_MODELS = (InvestigationInput, Profile, Evidence, TimelineEvent, Report, Image, Face)


def populate(db: Session, investigation: Investigation, source: Source) -> None:
    investigation.inputs.append(InvestigationInput(input_type=InputType.USERNAME, input_value="octocat"))
    investigation.profiles.append(Profile(source=source, username="octocat", profile_url="https://github.com/octocat"))
    db.flush()
    investigation.evidence.append(
        Evidence(evidence_type=EvidenceType.USERNAME, input_id=investigation.inputs[0].id, title="Username", observed_at=utc_now())
    )
    investigation.timeline_events.append(
        TimelineEvent(event_type=TimelineEventType.USERNAME_ADDED, event_key="k", title="Added", occurred_at=utc_now())
    )
    investigation.reports.append(Report(report_type=ReportType.JSON))
    db.add(make_face(make_image(investigation)))
    db.commit()
    for model in OWNED_MODELS:
        assert len(db.scalars(select(model)).all()) == 1, model.__name__


def assert_only_reference_data_left(db: Session, source: Source) -> None:
    for model in OWNED_MODELS:
        assert db.scalars(select(model)).all() == [], model.__name__
    assert db.get(Source, source.id) is not None


def test_orm_delete_of_investigation_removes_its_data(
    db: Session, investigation: Investigation, source: Source
) -> None:
    populate(db, investigation, source)
    db.delete(investigation)
    db.commit()
    assert_only_reference_data_left(db, source)


def test_sql_delete_of_investigation_cascades_in_database(
    db: Session, investigation: Investigation, source: Source
) -> None:
    populate(db, investigation, source)
    db.execute(text("DELETE FROM investigations WHERE id = :id"), {"id": investigation.id})
    db.commit()
    db.expunge_all()
    assert_only_reference_data_left(db, source)
