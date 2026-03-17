"""
End-to-end API tests for the Smart Legal Document Manager.
Run with: uv run pytest tests/ -v
"""

import httpx
import pytest

BASE_URL = "http://localhost:8000/api/v1"

# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE_URL, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def created_document(client):
    """Creates a document once and shares it across tests in this module."""
    response = client.post(
        "/documents/",
        json={
            "title": "NDA Agreement",
            "content": (
                "Party A agrees to keep all information confidential.\n"
                "This agreement is valid for 2 years.\n"
                "Governed by the laws of New York."
            ),
            "created_by": "alice@firm.com",
            "change_summary": "Initial draft",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


# ── 1. Document Creation ──────────────────────────────────────────────────────


class TestCreateDocument:

    def test_creates_document_with_201(self, client):
        response = client.post(
            "/documents/",
            json={
                "title": "Test Contract",
                "content": "Line one.\nLine two.\nLine three.",
                "created_by": "tester@firm.com",
            },
        )
        assert response.status_code == 201

    def test_response_has_expected_fields(self, client):
        response = client.post(
            "/documents/",
            json={
                "title": "Field Check Doc",
                "content": "Some content here.",
                "created_by": "tester@firm.com",
            },
        )
        data = response.json()
        assert "id" in data
        assert "title" in data
        assert "created_at" in data
        assert "versions" in data

    def test_first_version_is_created_automatically(self, created_document):
        assert len(created_document["versions"]) == 1
        assert created_document["versions"][0]["version_number"] == 1

    def test_version_records_author_and_timestamp(self, created_document):
        v = created_document["versions"][0]
        assert v["created_by"] == "alice@firm.com"
        assert v["created_at"] is not None

    def test_missing_title_returns_422(self, client):
        response = client.post(
            "/documents/",
            json={
                "content": "No title provided.",
                "created_by": "tester@firm.com",
            },
        )
        assert response.status_code == 422

    def test_missing_content_returns_422(self, client):
        response = client.post(
            "/documents/",
            json={
                "title": "No content doc",
                "created_by": "tester@firm.com",
            },
        )
        assert response.status_code == 422


# ── 2. Adding New Versions ────────────────────────────────────────────────────


class TestAddVersion:

    def test_add_version_returns_201(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/versions",
            json={
                "content": (
                    "Party A and Party B agree to keep all information confidential.\n"
                    "This agreement is valid for 5 years.\n"
                    "Governed by the laws of California.\n"
                    "Penalty clause: $10,000 for breach."
                ),
                "created_by": "bob@firm.com",
                "change_summary": "Extended duration, added penalty clause",
            },
        )
        assert response.status_code == 201

    def test_new_version_increments_version_number(self, client, created_document):
        doc_id = created_document["id"]
        # Add another version
        response = client.post(
            f"/documents/{doc_id}/versions",
            json={
                "content": "Completely new content for version check.\nSecond line here.",
                "created_by": "carol@firm.com",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["version_number"] >= 2

    def test_old_versions_are_never_overwritten(self, client, created_document):
        doc_id = created_document["id"]
        doc = client.get(f"/documents/{doc_id}").json()
        contents = [v["content"] for v in doc["versions"] if not v["is_deleted"]]
        # All versions must be present and distinct
        assert len(contents) >= 2
        assert len(set(contents)) == len(
            contents
        ), "Duplicate content found — versions were overwritten!"

    def test_identical_content_returns_409(self, client, created_document):
        doc_id = created_document["id"]
        # Get current latest content
        doc = client.get(f"/documents/{doc_id}").json()
        latest_content = [v for v in doc["versions"] if not v["is_deleted"]][-1][
            "content"
        ]

        response = client.post(
            f"/documents/{doc_id}/versions",
            json={
                "content": latest_content,
                "created_by": "alice@firm.com",
            },
        )
        assert response.status_code == 409
        assert "identical" in response.json()["detail"].lower()

    def test_version_on_nonexistent_document_returns_404(self, client):
        response = client.post(
            "/documents/999999/versions",
            json={
                "content": "Ghost content.",
                "created_by": "ghost@firm.com",
            },
        )
        assert response.status_code == 404


# ── 3. Reading Documents ──────────────────────────────────────────────────────


class TestReadDocuments:

    def test_list_documents_returns_200(self, client):
        response = client.get("/documents/")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_get_document_by_id(self, client, created_document):
        doc_id = created_document["id"]
        response = client.get(f"/documents/{doc_id}")
        assert response.status_code == 200
        assert response.json()["id"] == doc_id

    def test_get_nonexistent_document_returns_404(self, client):
        response = client.get("/documents/999999")
        assert response.status_code == 404

    def test_list_pagination(self, client):
        response = client.get("/documents/?skip=0&limit=2")
        assert response.status_code == 200
        assert len(response.json()) <= 2


# ── 4. Diff Feature ───────────────────────────────────────────────────────────


class TestDiff:

    def test_diff_returns_200(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 2,
            },
        )
        assert response.status_code == 200

    def test_diff_has_required_fields(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 2,
            },
        )
        data = response.json()
        assert "is_identical" in data
        assert "change_ratio" in data
        assert "summary" in data
        assert "lines" in data

    def test_diff_identifies_added_lines(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 2,
            },
        )
        change_types = [l["change_type"] for l in response.json()["lines"]]
        assert "added" in change_types

    def test_diff_identifies_removed_lines(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 2,
            },
        )
        change_types = [l["change_type"] for l in response.json()["lines"]]
        assert "removed" in change_types or "replaced" in change_types

    def test_diff_identical_versions_returns_is_identical_true(self, client):
        # Create a fresh document with two versions we control
        doc = client.post(
            "/documents/",
            json={
                "title": "Diff Identity Test",
                "content": "Line A.\nLine B.\nLine C.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        # Add a different version
        client.post(
            f"/documents/{doc_id}/versions",
            json={
                "content": "Line A.\nLine B.\nLine D.",
                "created_by": "tester@firm.com",
            },
        )

        # Diff v1 against itself
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 1,
            },
        )
        data = response.json()
        assert data["is_identical"] is True
        assert data["change_ratio"] == 0.0
        assert data["lines"] == []

    def test_diff_change_ratio_is_between_0_and_1(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 2,
            },
        )
        ratio = response.json()["change_ratio"]
        assert 0.0 <= ratio <= 1.0

    def test_diff_nonexistent_version_returns_404(self, client, created_document):
        doc_id = created_document["id"]
        response = client.post(
            f"/documents/{doc_id}/diff",
            json={
                "version_from": 1,
                "version_to": 9999,
            },
        )
        assert response.status_code == 404


# ── 5. Update Title ───────────────────────────────────────────────────────────


class TestUpdateTitle:

    def test_patch_title_returns_200(self, client, created_document):
        doc_id = created_document["id"]
        response = client.patch(
            f"/documents/{doc_id}", json={"title": "NDA Agreement - Revised Final"}
        )
        assert response.status_code == 200

    def test_patch_title_updates_correctly(self, client, created_document):
        doc_id = created_document["id"]
        new_title = "Completely New Title"
        client.patch(f"/documents/{doc_id}", json={"title": new_title})
        doc = client.get(f"/documents/{doc_id}").json()
        assert doc["title"] == new_title

    def test_patch_title_does_not_create_new_version(self, client, created_document):
        doc_id = created_document["id"]
        before = client.get(f"/documents/{doc_id}").json()
        version_count_before = len(
            [v for v in before["versions"] if not v["is_deleted"]]
        )

        client.patch(f"/documents/{doc_id}", json={"title": "Yet Another Title"})

        after = client.get(f"/documents/{doc_id}").json()
        version_count_after = len([v for v in after["versions"] if not v["is_deleted"]])

        assert version_count_before == version_count_after

    def test_patch_nonexistent_document_returns_404(self, client):
        response = client.patch("/documents/999999", json={"title": "Ghost"})
        assert response.status_code == 404


# ── 6. Delete Version ─────────────────────────────────────────────────────────


class TestDeleteVersion:

    def test_delete_single_version_returns_204(self, client):
        # Create a fresh doc with 2 versions
        doc = client.post(
            "/documents/",
            json={
                "title": "Delete Version Test",
                "content": "Original content line one.\nLine two.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        client.post(
            f"/documents/{doc_id}/versions",
            json={
                "content": "Updated content line one.\nLine two.\nLine three.",
                "created_by": "tester@firm.com",
            },
        )

        response = client.delete(f"/documents/{doc_id}/versions/1")
        assert response.status_code == 204

    def test_deleted_version_is_soft_deleted_not_removed(self, client):
        doc = client.post(
            "/documents/",
            json={
                "title": "Soft Delete Check",
                "content": "Version one content.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        client.post(
            f"/documents/{doc_id}/versions",
            json={
                "content": "Version two content, clearly different.",
                "created_by": "tester@firm.com",
            },
        )

        client.delete(f"/documents/{doc_id}/versions/1")
        doc = client.get(f"/documents/{doc_id}").json()

        all_versions = doc["versions"]
        deleted = [v for v in all_versions if v["version_number"] == 1]
        assert len(deleted) == 1
        assert deleted[0]["is_deleted"] is True

    def test_cannot_delete_last_remaining_version(self, client):
        doc = client.post(
            "/documents/",
            json={
                "title": "Last Version Guard Test",
                "content": "Only version content.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        response = client.delete(f"/documents/{doc_id}/versions/1")
        assert response.status_code == 400
        assert "only remaining version" in response.json()["detail"].lower()


# ── 7. Delete Document ────────────────────────────────────────────────────────


class TestDeleteDocument:

    def test_delete_document_returns_204(self, client):
        doc = client.post(
            "/documents/",
            json={
                "title": "To Be Deleted",
                "content": "Temporary content.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        response = client.delete(f"/documents/{doc_id}")
        assert response.status_code == 204

    def test_deleted_document_not_accessible(self, client):
        doc = client.post(
            "/documents/",
            json={
                "title": "Will Be Gone",
                "content": "Gone soon.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        client.delete(f"/documents/{doc_id}")
        response = client.get(f"/documents/{doc_id}")
        assert response.status_code == 404

    def test_deleted_document_not_in_list(self, client):
        doc = client.post(
            "/documents/",
            json={
                "title": "Should Vanish From List",
                "content": "Vanishing content.",
                "created_by": "tester@firm.com",
            },
        ).json()
        doc_id = doc["id"]

        client.delete(f"/documents/{doc_id}")
        all_docs = client.get("/documents/").json()
        ids = [d["id"] for d in all_docs]
        assert doc_id not in ids

    def test_delete_nonexistent_document_returns_404(self, client):
        response = client.delete("/documents/999999")
        assert response.status_code == 404


# ── 8. Health Check ───────────────────────────────────────────────────────────


class TestHealth:

    def test_health_endpoint(self, client):
        response = httpx.get("http://localhost:8000/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
