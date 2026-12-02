"""
posts/test_claims.py — Claiming a live post, the admin sending both people to an office,
and the handover resolving the post and taking it off the public feed.
"""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.matching.models import Match
from apps.notifications.models import Notification
from apps.posts.models import Category, Claim, HandoverOffice, Post


def make_user(email, reg, **extra):
    return User.objects.create_user(
        email=email, registration_number=reg, password="TestPassword123", full_name=email.split("@")[0], **extra
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def people(db):
    call_command("seed_data")
    return {
        "finder": make_user("claim.finder@iitrpr.ac.in", "2024CSM1080"),
        "owner": make_user("claim.owner@iitrpr.ac.in", "2024CSM1081", phone="9876543210", hostel="Beas"),
        "other": make_user("claim.other@iitrpr.ac.in", "2024CSM1082"),
        "admin": make_user("claim.admin@iitrpr.ac.in", "2024CSM1083", is_staff=True),
    }


@pytest.fixture
def office(db):
    return HandoverOffice.objects.get(name="Security Office")


def make_post(author, post_type=Post.PostType.FOUND, status=Post.Status.APPROVED, **fields):
    return Post.objects.create(
        author=author,
        post_type=post_type,
        category=Category.objects.get(slug="keys"),
        title="Key ring with red tag",
        description="Three keys on a red ring",
        last_seen_place="Cafeteria",
        last_seen_time=timezone.now() - timedelta(hours=3),
        status=status,
        **fields,
    )


CLAIM = {"message": "These are my hostel keys, the tag says B-214.", "contact_phone": "9000000000"}


@pytest.mark.django_db
class TestOffices:
    def test_seeded_offices_are_listed(self, client):
        res = client.get("/api/v1/posts/offices/")
        assert res.status_code == 200
        names = [o["name"] for o in res.json()["data"]]
        assert "Central Library Front Desk" in names
        assert "Computer Science & Engineering Department Office" in names
        assert "Security Office" in names

    def test_inactive_offices_are_not_offered(self, client, office):
        office.is_active = False
        office.save()
        names = [o["name"] for o in client.get("/api/v1/posts/offices/").json()["data"]]
        assert "Security Office" not in names

    def test_found_report_records_the_office(self, people, office):
        res = client_for(people["finder"]).post(
            "/api/v1/posts/found/",
            {
                "title": "Blue umbrella",
                "category": "umbrella",
                "description": "Folding umbrella",
                "last_seen_place": "Library",
                "last_seen_time": "2026-10-20T10:00:00Z",
                "custody_location": "admin_office",
                "handover_office": office.pk,
            },
            format="multipart",
        )
        assert res.status_code == 201, res.content
        assert Post.objects.get(pk=res.json()["data"]["id"]).handover_office == office

    def test_admin_manages_offices(self, people):
        admin = client_for(people["admin"])
        res = admin.post("/api/v1/adminpanel/offices/", {"name": "Raavi Hostel Office", "location": "Raavi Hostel"})
        assert res.status_code == 201
        pk = res.json()["data"]["id"]
        assert admin.patch(f"/api/v1/adminpanel/offices/{pk}/", {"hours": "9 am - 5 pm"}).status_code == 200
        assert HandoverOffice.objects.get(pk=pk).hours == "9 am - 5 pm"
        assert client_for(people["owner"]).get("/api/v1/adminpanel/offices/").status_code == 403


@pytest.mark.django_db
class TestClaiming:
    def test_claim_notifies_every_admin_with_full_details(self, people):
        post = make_post(people["finder"])
        res = client_for(people["owner"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM)
        assert res.status_code == 201, res.content

        claim = Claim.objects.get()
        assert claim.claimant == people["owner"] and claim.status == Claim.Status.PENDING
        note = Notification.objects.get(recipient=people["admin"])
        for detail in ("2024CSM1081", "claim.owner@iitrpr.ac.in", "9000000000", "B-214", "claim.finder@iitrpr.ac.in", "Cafeteria"):
            assert detail in note.body
        # The claimant gets a receipt
        assert Notification.objects.filter(recipient=people["owner"], data__claim_id=str(claim.id)).exists()

    def test_lost_posts_can_be_claimed_by_a_finder(self, people):
        post = make_post(people["owner"], post_type=Post.PostType.LOST)
        res = client_for(people["finder"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM)
        assert res.status_code == 201
        assert "says they found this lost item" in Notification.objects.get(recipient=people["admin"]).body

    def test_cannot_claim_own_post_twice_or_a_hidden_one(self, people):
        post = make_post(people["finder"])
        assert client_for(people["finder"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM).status_code == 400

        owner = client_for(people["owner"])
        assert owner.post(f"/api/v1/posts/{post.id}/claim/", CLAIM).status_code == 201
        assert owner.post(f"/api/v1/posts/{post.id}/claim/", CLAIM).status_code == 400

        pending = make_post(people["finder"], status=Post.Status.PENDING)
        assert owner.post(f"/api/v1/posts/{pending.id}/claim/", CLAIM).status_code == 404
        private = make_post(people["finder"], inform_admin_privately=True)
        assert owner.post(f"/api/v1/posts/{private.id}/claim/", CLAIM).status_code == 404

    def test_claim_needs_a_message(self, people):
        post = make_post(people["finder"])
        res = client_for(people["owner"]).post(f"/api/v1/posts/{post.id}/claim/", {"message": "mine"})
        assert res.status_code == 400

    def test_claimant_sees_their_claims(self, people):
        post = make_post(people["finder"])
        client_for(people["owner"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM)
        data = client_for(people["owner"]).get("/api/v1/posts/claims/mine/").json()["data"]
        assert [c["post_title"] for c in data] == [post.title]
        assert client_for(people["other"]).get("/api/v1/posts/claims/mine/").json()["data"] == []


@pytest.mark.django_db
class TestHandover:
    def claim(self, people, post=None):
        post = post or make_post(people["finder"])
        client_for(people["owner"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM)
        return Claim.objects.get(post=post, claimant=people["owner"])

    def act(self, people, claim, **payload):
        return client_for(people["admin"]).post(f"/api/v1/adminpanel/claims/{claim.id}/action/", payload, format="json")

    def test_admin_sees_open_claims_with_hidden_proof(self, people):
        post = make_post(people["owner"], post_type=Post.PostType.LOST, hidden_proof="Scratch near the lock")
        client_for(people["finder"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM)
        data = client_for(people["admin"]).get("/api/v1/adminpanel/claims/").json()["data"]
        assert len(data) == 1
        assert data[0]["post"]["hidden_proof"] == "Scratch near the lock"
        assert data[0]["claimant"]["email"] == "claim.finder@iitrpr.ac.in"
        assert client_for(people["owner"]).get("/api/v1/adminpanel/claims/").status_code == 403

    def test_directing_tells_owner_and_finder_where_to_go(self, people, office):
        claim = self.claim(people)
        res = self.act(people, claim, action="DIRECT", office=office.pk, note="Bring your ID")
        assert res.status_code == 200, res.content
        claim.refresh_from_db()
        assert claim.status == Claim.Status.DIRECTED and claim.office == office

        owner_note = Notification.objects.filter(recipient=people["owner"], title__startswith="Collect").get()
        finder_note = Notification.objects.filter(recipient=people["finder"], title__startswith="Hand").get()
        assert "Security Office (Main Gate)" in owner_note.body and "Bring your ID" in owner_note.body
        assert "Security Office" in finder_note.body

    def test_handover_needs_an_office_first(self, people):
        claim = self.claim(people)
        assert self.act(people, claim, action="HANDED_OVER").status_code == 400
        assert self.act(people, claim, action="DIRECT").status_code == 400

    def test_handover_resolves_post_and_removes_it_from_feed(self, people, office, client):
        post = make_post(people["finder"])
        claim = self.claim(people, post)
        client_for(people["other"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM)
        lost = make_post(people["owner"], post_type=Post.PostType.LOST)
        match = Match.objects.create(lost_post=lost, found_post=post, score=0.9)

        assert any(p["id"] == str(post.id) for p in client.get("/api/v1/posts/feed/").json()["data"])

        self.act(people, claim, action="DIRECT", office=office.pk)
        res = self.act(people, claim, action="HANDED_OVER", note="Owner showed ID")
        assert res.status_code == 200, res.content

        post.refresh_from_db()
        claim.refresh_from_db()
        match.refresh_from_db()
        assert post.status == Post.Status.RETURNED
        assert post.get_status_display() == "Resolved"
        assert claim.status == Claim.Status.HANDED_OVER and claim.resolved_at
        # The other claimant's claim is closed and they are told why
        other = Claim.objects.get(claimant=people["other"])
        assert other.status == Claim.Status.REJECTED
        assert Notification.objects.filter(recipient=people["other"], title="Your claim was not accepted").exists()
        assert match.status == Match.Status.DISMISSED

        assert all(p["id"] != str(post.id) for p in client.get("/api/v1/posts/feed/").json()["data"])
        assert client.get(f"/api/v1/posts/{post.id}/").status_code in (403, 404)
        # And it can't be claimed or handed over again
        assert self.act(people, claim, action="HANDED_OVER").status_code == 400
        assert client_for(people["other"]).post(f"/api/v1/posts/{post.id}/claim/", CLAIM).status_code == 404

    def test_reject_needs_a_reason_and_notifies(self, people):
        claim = self.claim(people)
        assert self.act(people, claim, action="REJECT").status_code == 400
        assert self.act(people, claim, action="REJECT", note="Description doesn't match").status_code == 200
        claim.refresh_from_db()
        assert claim.status == Claim.Status.REJECTED
        note = Notification.objects.get(recipient=people["owner"], title="Your claim was not accepted")
        assert "doesn't match" in note.body
        # Post stays live and the student may claim again
        assert claim.post.status == Post.Status.APPROVED
        assert client_for(people["owner"]).post(f"/api/v1/posts/{claim.post_id}/claim/", CLAIM).status_code == 201

    def test_claim_notifications_link_to_the_right_page(self, people):
        self.claim(people)
        admin_items = client_for(people["admin"]).get("/api/v1/notifications/").json()
        admin_items = admin_items.get("results", admin_items) if isinstance(admin_items, dict) else admin_items
        assert admin_items[0]["action_url"] == "/admin/claims"
        owner_items = client_for(people["owner"]).get("/api/v1/notifications/").json()
        owner_items = owner_items.get("results", owner_items) if isinstance(owner_items, dict) else owner_items
        assert owner_items[0]["action_url"] == "/my-reports"


@pytest.mark.django_db
def test_matches_can_only_be_handed_over_at_an_office(people):
    found = make_post(people["finder"])
    lost = make_post(people["owner"], post_type=Post.PostType.LOST)
    match = Match.objects.create(lost_post=lost, found_post=found, score=0.9)
    admin = client_for(people["admin"])
    assert admin.post(f"/api/v1/matching/{match.id}/meeting-mode/", {"meeting_mode": "direct"}).status_code == 400
    assert admin.post(f"/api/v1/matching/{match.id}/meeting-mode/", {"meeting_mode": "office"}).status_code == 200
