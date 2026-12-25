"""
The regulation pack: a shared regulation is read by every organization,
changed by none, and gives way to an organization's own copy.
"""
import pytest

from tests.test_api_flow import RULE, analyse  # noqa: F401

TITLE = "P 118 (test)"


@pytest.fixture
def pack(world, db):
    """The first organization's regulation, indexed, with a copy of it in the pack."""
    from app.models import KBChunk, KBSourceStatus, KnowledgeSource
    from app.services import regulation_pack
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == world.source_id).one()
    source.status = KBSourceStatus.INDEXED
    db.add(KBChunk(knowledge_source_id=source.id, org_id=source.org_id, chunk_index=0,
                   chunk_text=RULE, embedding=[0.1] * 768))
    db.commit()
    return regulation_pack.share_copy(db, source.id)


def sources(account):
    return account.get("/api/v1/kb/sources").json()


def test_another_organization_sees_and_searches_the_shared_regulation(world, pack, signup, db):
    from app.services.knowledge_base import KnowledgeBaseService
    other = signup("Atelier Beta")
    listed = sources(other)
    assert [(s["title"], s["shared"], s["chunks_count"]) for s in listed] == [(TITLE, True, 1)]
    shown = other.get(f"/api/v1/kb/sources/{pack.id}")
    assert shown.status_code == 200 and shown.json()["shared"] is True and shown.json()["meta_data"] is None

    org_id = other.get("/api/v1/organizations").json()[0]["id"]
    found = __import__("asyncio").run(KnowledgeBaseService(db).semantic_search(
        "latimea usilor de evacuare", org_id=org_id, min_similarity=0.0))
    assert [r["content"] for r in found] == [RULE]

    # the first step of the checklist is done before they upload anything
    steps = {s["key"]: s["done"] for s in other.get("/api/v1/dashboard/onboarding").json()["steps"]}
    assert steps["regulation"] is True and steps["project"] is False


def test_nobody_can_change_a_shared_regulation_through_the_api(world, pack, signup, db):
    from app.models import KBChunk, KnowledgeSource
    other = signup("Atelier Beta")
    for account in (other, world.owner):
        assert account.delete(f"/api/v1/kb/sources/{pack.id}").status_code == 404
        assert account.post(f"/api/v1/kb/sources/{pack.id}/reingest").status_code == 404
        assert account.post(f"/api/v1/kb/sources/{pack.id}/cancel").status_code == 404
    db.expire_all()
    assert db.query(KnowledgeSource).filter(KnowledgeSource.id == pack.id).count() == 1
    assert db.query(KBChunk).filter(KBChunk.knowledge_source_id == pack.id).count() == 1


def test_an_organizations_own_copy_wins_so_nothing_is_found_twice(world, pack, db):
    from app.services.knowledge_base import KnowledgeBaseService
    assert [(s["id"], s["shared"]) for s in sources(world.owner)] == [(world.source_id, False)]
    assert world.owner.get(f"/api/v1/kb/sources/{pack.id}").status_code == 404
    found = __import__("asyncio").run(KnowledgeBaseService(db).semantic_search(
        "latimea usilor de evacuare", org_id=world.org_id, min_similarity=0.0))
    assert len(found) == 1


def test_a_shared_regulation_does_not_count_against_the_plan(world, pack, signup):
    other = signup("Atelier Beta")
    assert other.get("/api/v1/kb/stats").json()["total_sources"] == 0


def test_a_private_regulation_stays_private(world, signup, db):
    """Only what is put in the pack is shared: an organization's own upload is not."""
    other = signup("Atelier Beta")
    assert sources(other) == []
    assert other.get(f"/api/v1/kb/sources/{world.source_id}").status_code == 404


def test_the_pack_refuses_what_it_cannot_share_and_can_be_emptied(world, pack, db):
    from app.services import regulation_pack
    with pytest.raises(ValueError, match="already in the pack"):
        regulation_pack.share_copy(db, world.source_id)
    with pytest.raises(ValueError, match="already shared"):
        regulation_pack.share_copy(db, pack.id)
    assert regulation_pack.remove(db, world.source_id) is False          # an organization's own: not from here
    assert regulation_pack.remove(db, pack.id) is True
    assert regulation_pack.shared(db) == []


def test_loading_a_file_indexes_it_for_everyone(world, signup, db, tmp_path, outside):
    import asyncio
    from app.services import regulation_pack
    path = tmp_path / "norm.txt"
    path.write_text("Art. 1. " + RULE + "\n\n" + "Art. 2. Scarile de evacuare au latimea de cel putin 1,20 m. " * 5, encoding="utf-8")
    source = asyncio.run(regulation_pack.load_file(db, path, "Normativ de test", language="ro", standard_code="NT 1"))
    assert source.org_id is None and source.status.value == "indexed"
    other = signup("Atelier Beta")
    assert ("Normativ de test", True) in [(s["title"], s["shared"]) for s in sources(other)]
    with pytest.raises(ValueError, match="Unsupported"):
        asyncio.run(regulation_pack.load_file(db, tmp_path / "norm.xls", "Altceva"))


def test_figures_left_without_an_embedding_are_finished_without_resending_the_rest(world, pack, db):
    from app.models import KBImage, KnowledgeSource
    from app.services import regulation_pack

    def figure(index, embedding=None, kind=".png"):
        db.add(KBImage(knowledge_source_id=pack.id, org_id=None, storage_key=f"shared/kb/{pack.id}/images/{index}{kind}",
                       image_hash=f"h{index}", image_index=index, format=kind, content_type="image/png", size_bytes=9000,
                       visual_embedding=embedding))
    figure(0, [0.2] * 768)
    for index in (1, 2, 3, 4, 5):
        figure(index)
    figure(6, kind=".emf")                                   # a vector figure is never sent
    db.commit()

    sent = []

    def embed(data):                                         # the service answers twice, then refuses
        sent.append(data)
        return [0.3] * 768 if len(sent) <= 2 else None

    result = regulation_pack.finish_images(db, pack.id, embed=embed, fetch=lambda key: key)
    assert result == {"done": 2, "left": 3} and len(sent) == 5 and not any(key.endswith("/0.png") for key in sent)
    db.expire_all()
    assert db.query(KnowledgeSource).filter(KnowledgeSource.id == pack.id).one().meta_data["images_embedded"] == 3

    again = regulation_pack.finish_images(db, pack.id, embed=lambda data: [0.4] * 768, fetch=lambda key: key)
    assert again == {"done": 3, "left": 0}
    with pytest.raises(ValueError):
        regulation_pack.finish_images(db, world.source_id, embed=embed, fetch=lambda key: key)   # not a shared one
    assert regulation_pack.remove(db, pack.id) is True
    assert db.query(KBImage).filter(KBImage.knowledge_source_id == pack.id).count() == 0
