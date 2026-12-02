"""
posts/claims.py — What happens to a claim, and to its post, at each admin step.

    pending ──direct──▶ directed ──hand over──▶ handed_over   (post becomes RETURNED / "Resolved")
       └──────────reject──────────┴──▶ rejected

Every handover goes through an administration office: a claim can only be marked handed
over after an admin has sent both people to one.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.adminpanel.models import PostAuditLog
from apps.notifications.events import (
    notify_claim_directed,
    notify_claim_handed_over,
    notify_claim_rejected,
)
from apps.posts.models import Claim, Post

ITEM_RETURNED_NOTE = "The item has been returned to its owner, so this claim was closed."


def _require_open(claim: Claim) -> None:
    if not claim.is_open:
        raise ValidationError(f"This claim is already {claim.get_status_display().lower()}.")


def direct_claim(claim: Claim, office, admin, note: str = "") -> Claim:
    """Send the owner and the finder to an office. Can be repeated to change the office."""
    _require_open(claim)
    if claim.post.status != Post.Status.APPROVED:
        raise ValidationError("This report is no longer live, so the claim can't be arranged.")
    claim.status = Claim.Status.DIRECTED
    claim.office = office
    claim.admin_note = note
    claim.handled_by = admin
    claim.save(update_fields=["status", "office", "admin_note", "handled_by", "updated_at"])
    PostAuditLog.objects.create(
        post=claim.post,
        admin=admin,
        action="CLAIM_DIRECTED",
        previous_status=claim.post.status,
        new_status=claim.post.status,
        notes=f"Claim {claim.id} sent to {office.full_label}. {note}".strip(),
    )
    notify_claim_directed(claim)
    return claim


def reject_claim(claim: Claim, admin, note: str = "") -> Claim:
    _require_open(claim)
    claim.status = Claim.Status.REJECTED
    claim.admin_note = note
    claim.handled_by = admin
    claim.resolved_at = timezone.now()
    claim.save(update_fields=["status", "admin_note", "handled_by", "resolved_at", "updated_at"])
    notify_claim_rejected(claim)
    return claim


def close_open_claims(post: Post, admin, exclude: Claim | None = None) -> None:
    """Close every other open claim once a post is resolved, telling each claimant why."""
    others = post.claims.filter(status__in=Claim.OPEN_STATUSES).select_related("post", "claimant")
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    for other in others:
        other.status = Claim.Status.REJECTED
        other.admin_note = ITEM_RETURNED_NOTE
        other.handled_by = admin
        other.resolved_at = timezone.now()
        other.save(update_fields=["status", "admin_note", "handled_by", "resolved_at", "updated_at"])
        notify_claim_rejected(other)


def _dismiss_open_matches(post: Post, admin) -> None:
    """Suggested matches for a resolved post would only clutter the match queue."""
    from apps.matching.models import Match, MatchAuditLog

    open_statuses = [
        Match.Status.SUGGESTED,
        Match.Status.CONFIRMED,
        Match.Status.PROOF_PENDING,
        Match.Status.VERIFIED,
    ]
    field = "lost_post" if post.post_type == Post.PostType.LOST else "found_post"
    for match in Match.objects.filter(**{field: post, "status__in": open_statuses}):
        from_status = match.status
        match.status = Match.Status.DISMISSED
        match.save(update_fields=["status", "updated_at"])
        MatchAuditLog.objects.create(
            match=match,
            admin=admin,
            action="DISMISSED_POST_RESOLVED",
            from_status=from_status,
            to_status=Match.Status.DISMISSED,
            notes=f'"{post.title}" was resolved through a claim.',
        )


def hand_over_claim(claim: Claim, admin, note: str = "") -> Claim:
    """The office handed the item over: resolve the post and take it off the public feed."""
    with transaction.atomic():
        # Lock only the claim: Postgres refuses FOR UPDATE on the outer-joined (nullable) office
        claim = Claim.objects.select_for_update(of=("self",)).select_related("post", "office").get(pk=claim.pk)
        _require_open(claim)
        if claim.status != Claim.Status.DIRECTED:
            raise ValidationError(
                "Send the claimant to a handover office first; items are only handed over at an office."
            )
        claim.status = Claim.Status.HANDED_OVER
        if note:
            claim.admin_note = note
        claim.handled_by = admin
        claim.resolved_at = timezone.now()
        claim.save(update_fields=["status", "admin_note", "handled_by", "resolved_at", "updated_at"])

        post = claim.post
        previous_status = post.status
        post.status = Post.Status.RETURNED
        post.save(update_fields=["status", "updated_at"])
        PostAuditLog.objects.create(
            post=post,
            admin=admin,
            action="RETURN",
            previous_status=previous_status,
            new_status=Post.Status.RETURNED,
            notes=f"Handed over at {claim.office.full_label} (claim {claim.id}). {note}".strip(),
        )
        close_open_claims(post, admin, exclude=claim)
        _dismiss_open_matches(post, admin)

    notify_claim_handed_over(claim)
    return claim
