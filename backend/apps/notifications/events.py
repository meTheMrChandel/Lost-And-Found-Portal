"""
notifications/events.py — Who gets told what when a report or match changes.

Each function is called once by the view that performs the change, so every event
produces exactly one notification per recipient.
"""

from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import User
from apps.notifications.models import Notification
from apps.notifications.services import create_notification

NotifType = Notification.NotifType


def notify_admins_new_report(post) -> None:
    """In-app only: the review-SLA alert already emails admins about reports left waiting."""
    kind = "lost" if post.post_type == post.PostType.LOST else "found"
    body = f'"{post.title}" was submitted and is waiting in the case queue.'
    item = post.registered_item
    if item is not None:
        body += f' It was reported from the QR sticker on {item.owner.full_name or item.owner.email}\'s "{item.name}".'
    admins = User.objects.filter(is_staff=True, is_active=True, is_banned=False).exclude(pk=post.author_id)
    for admin in admins:
        create_notification(
            recipient=admin,
            notif_type=NotifType.GENERAL,
            title=f"New {kind} report to review",
            body=body,
            data={"post_id": str(post.id)},
            send_email_copy=False,
        )


def notify_reporter_received(post) -> None:
    """In-app confirmation, so the reporter knows the report arrived before any review."""
    if post.author is None:
        return
    create_notification(
        recipient=post.author,
        notif_type=NotifType.GENERAL,
        title="We received your report",
        body=f'"{post.title}" is waiting for an admin to review it. You\'ll be notified when it\'s approved.',
        data={"post_id": str(post.id)},
        send_email_copy=False,
    )


CUSTODY_LABELS = {
    "finder": "The finder is keeping it for now.",
    "admin_office": "It has been left at the admin office.",
    "security_office": "It has been left at the security office.",
}


def notify_owner_item_found(post) -> None:
    """Tell a registered item's owner that someone scanned its sticker and reported finding it.

    The finder isn't named: handovers stay admin-verified, so the owner hears from the admin office.
    """
    item = post.registered_item
    if item is None or item.owner_id == post.author_id:
        return
    where = CUSTODY_LABELS.get(post.custody_location, "")
    create_notification(
        recipient=item.owner,
        notif_type=NotifType.MATCH_FOUND,
        title=f'Someone found your "{item.name}"',
        body=(
            f'A student scanned the QR sticker on your "{item.name}" and reported finding it. {where} '
            "The campus admin office will verify that it's yours and contact you about the handover."
        ).replace("  ", " "),
        data={"post_id": str(post.id), "item_id": str(item.id)},
    )


def notify_author_of_review(post, action: str, remarks: str) -> None:
    """Tell the author what an admin decided about their report."""
    reason = f"\n\nAdmin note: {remarks}" if remarks else ""
    # Approval starts the expiry timer, so say how long the post stays up
    listed_until = (
        f" It stays listed until {timezone.localtime(post.expires_at):%d %b %Y} unless you renew it."
        if post.expires_at
        else ""
    )
    messages = {
        "APPROVE": (
            NotifType.POST_APPROVED,
            "Your report is live",
            f'"{post.title}" was approved and is now on the campus feed.{listed_until}{reason}',
        ),
        "REJECT": (
            NotifType.POST_REJECTED,
            "Your report was not approved",
            f'"{post.title}" was rejected.{reason}',
        ),
        "INFO_REQUESTED": (
            NotifType.INFO_REQUESTED,
            "More information needed",
            f'An admin needs more details about "{post.title}". '
            f"Update the report from My Reports to send it back for review.{reason}",
        ),
        "HIDE": (
            NotifType.GENERAL,
            "Your report was hidden",
            f'"{post.title}" was hidden from the campus feed by an admin.{reason}',
        ),
        # Sent before the post is deleted, so it can still name the report
        "DELETE": (
            NotifType.GENERAL,
            "Your report was removed",
            f'"{post.title}" was removed from the portal by an admin.{reason}',
        ),
    }
    if action not in messages or post.author is None:
        return
    notif_type, title, body = messages[action]
    create_notification(
        recipient=post.author,
        notif_type=notif_type,
        title=title,
        body=body,
        data={"post_id": str(post.id), "action": action},
    )


def notify_owner_possible_match(match) -> None:
    """A found report the engine ranked in the lost report's top suggestions."""
    lost, found = match.lost_post, match.found_post
    if lost.author is None:
        return
    # Reports kept off the public feed are not linked; an admin handles those
    public = not (found.category.is_sensitive or found.inform_admin_privately)
    place = f" near {found.last_seen_place}" if public and found.last_seen_place else ""
    data = {"match_id": str(match.id), "post_id": str(lost.id), "event": "possible_match"}
    if public:
        data["found_post_id"] = str(found.id)
    create_notification(
        recipient=lost.author,
        notif_type=NotifType.MATCH_FOUND,
        title="This might be yours",
        body=(
            f'Someone reported finding an item{place} that looks like your "{lost.title}". '
            "Take a look. Before any handover, an admin will check the hidden proof you gave."
        ),
        data=data,
    )


def notify_match_confirmed(match) -> None:
    lost, found = match.lost_post, match.found_post
    create_notification(
        recipient=lost.author,
        notif_type=NotifType.MATCH_FOUND,
        title="A possible match for your lost item",
        body=f'A found item may be your "{lost.title}". An admin will check your hidden proof before any handover.',
        data={"match_id": str(match.id), "post_id": str(lost.id)},
    )
    create_notification(
        recipient=found.author,
        notif_type=NotifType.MATCH_FOUND,
        title="Someone may own the item you found",
        body=f'An admin is verifying the owner of "{found.title}" and will contact you about the handover.',
        data={"match_id": str(match.id), "post_id": str(found.id)},
    )


def notify_handover_ready(match) -> None:
    # The code itself is handed over by the admin, never sent by notification or email
    lost = match.lost_post
    create_notification(
        recipient=lost.author,
        notif_type=NotifType.HANDOVER_READY,
        title="Your item is ready for handover",
        body=f'Ownership of "{lost.title}" is verified. The admin will give you a one-time handover code to collect it.',
        data={"match_id": str(match.id), "post_id": str(lost.id)},
    )


def notify_case_closed(match) -> None:
    lost, found = match.lost_post, match.found_post
    reward = match.reward_amount_settled or 0
    reward_line = f" A reward of ₹{reward} was recorded for the finder." if reward else ""
    create_notification(
        recipient=lost.author,
        notif_type=NotifType.REWARD_RECORDED,
        title="Case closed: item returned",
        body=f'"{lost.title}" is marked returned.{reward_line}',
        data={"match_id": str(match.id), "post_id": str(lost.id)},
    )
    create_notification(
        recipient=found.author,
        notif_type=NotifType.REWARD_RECORDED,
        title="Thank you for returning an item",
        body=f'"{found.title}" was handed back to its owner.'
        + (f" A reward of ₹{reward} was recorded for you." if reward else ""),
        data={"match_id": str(match.id), "post_id": str(found.id)},
    )


def notify_admins_abuse_report(report, auto_hidden: bool) -> None:
    """In-app for every report; an auto-hide is urgent enough to email as well."""
    post = report.post
    if auto_hidden:
        title = f'Post hidden after {post.abuse_reports.count()} abuse reports'
        body = f'"{post.title}" was hidden automatically. Review it in Abuse Reports and restore or remove it.'
    else:
        title = "New abuse report"
        body = f'"{post.title}" was reported as {report.get_reason_display().lower()}.'
    admins = User.objects.filter(is_staff=True, is_active=True, is_banned=False)
    for admin in admins:
        create_notification(
            recipient=admin,
            notif_type=NotifType.GENERAL,
            title=title,
            body=body,
            data={"post_id": str(post.id), "abuse_report_id": str(report.id)},
            send_email_copy=auto_hidden,
        )


def notify_author_auto_hidden(post) -> None:
    if post.author is None:
        return
    create_notification(
        recipient=post.author,
        notif_type=NotifType.GENERAL,
        title="Your report was hidden for review",
        body=f'"{post.title}" was reported by several users and is hidden until an admin reviews it.',
        data={"post_id": str(post.id)},
    )


def notify_assignee(post, assignee, assigned_by, remarks: str) -> None:
    note = f"\n\nNote from {assigned_by.full_name or assigned_by.email}: {remarks}" if remarks else ""
    create_notification(
        recipient=assignee,
        notif_type=NotifType.GENERAL,
        title="A case was assigned to you",
        body=f'{assigned_by.full_name or assigned_by.email} assigned "{post.title}" to you in the case queue.{note}',
        data={"post_id": str(post.id)},
    )


SCAN_ALERT_QUIET_PERIOD = timedelta(minutes=30)


def notify_owner_sticker_scanned(item, scanned_by) -> None:
    """Tell an item's owner its QR sticker was just scanned by someone else.

    ``scanned_by`` is None for scans from a phone camera without signing in. The scanner is
    never named, and repeat scans of the same sticker within the quiet period send nothing.
    """
    if scanned_by is not None and scanned_by.pk == item.owner_id:
        return
    recent = Notification.objects.filter(
        recipient_id=item.owner_id,
        data__item_id=str(item.id),
        data__event="sticker_scanned",
        created_at__gte=timezone.now() - SCAN_ALERT_QUIET_PERIOD,
    )
    if recent.exists():
        return
    create_notification(
        recipient=item.owner,
        notif_type=NotifType.GENERAL,
        title=f'Your "{item.name}" QR sticker was scanned',
        body=(
            f'Someone just scanned the QR sticker on your "{item.name}". If they report finding it, '
            "you'll be notified and the campus admin office will arrange the handover."
        ),
        data={"item_id": str(item.id), "event": "sticker_scanned"},
    )


# ─── Claims ───────────────────────────────────────────────────────────────────

def claim_parties(claim):
    """(owner, finder) of the item a claim is about: on a found post the claimant is the owner."""
    post = claim.post
    if post.post_type == post.PostType.FOUND:
        return claim.claimant, post.author
    return post.author, claim.claimant


def _describe_person(user, phone: str = "") -> str:
    if user is None:
        return "  (account deleted)"
    lines = [
        f"  Name: {user.full_name or '-'}",
        f"  Registration no.: {user.registration_number or '-'}",
        f"  Email: {user.email}",
        f"  Phone: {phone or user.phone or 'not given'}",
    ]
    extra = ", ".join(v for v in (user.department, user.program_year, user.hostel) if v)
    if extra:
        lines.append(f"  Department / year / hostel: {extra}")
    return "\n".join(lines)


def _claim_data(claim) -> dict:
    return {"claim_id": str(claim.id), "post_id": str(claim.post_id), "event": "claim"}


def notify_admins_new_claim(claim) -> None:
    """Every admin gets the full claim, in-app and by email, so they can arrange the handover."""
    post = claim.post
    is_found = post.post_type == post.PostType.FOUND
    claimant = claim.claimant
    who = (claimant.full_name or claimant.email) if claimant else "A student"
    says = "says this found item is theirs" if is_found else "says they found this lost item"
    when = timezone.localtime(post.last_seen_time).strftime("%d %b %Y, %I:%M %p")

    report = [
        f"  Item: {post.title} ({post.category.name})",
        f"  Description: {post.description}",
        f"  {'Found at' if is_found else 'Last seen at'}: {post.last_seen_place}, {when}",
    ]
    if is_found:
        if post.handover_office:
            report.append(f"  Handover office chosen by finder: {post.handover_office.full_label}")
        report.append(f"  Custody: {post.get_custody_location_display() or 'not given'}")
    elif post.reward_amount:
        report.append(f"  Reward offered: ₹{post.reward_amount}")

    body = (
        f'{who} {says}: "{post.title}".\n\n'
        f"Claimant:\n{_describe_person(claimant, claim.contact_phone)}\n\n"
        f"Their message:\n{claim.message}\n\n"
        f"The {'found' if is_found else 'lost'} report:\n" + "\n".join(report) + "\n\n"
        f"{'Finder' if is_found else 'Owner'} who reported it:\n{_describe_person(post.author)}\n\n"
        "Open Claims in the admin portal to send both of them to a handover office."
    )
    admins = User.objects.filter(is_staff=True, is_active=True, is_banned=False)
    if claimant is not None:
        admins = admins.exclude(pk=claimant.pk)
    for admin in admins:
        create_notification(
            recipient=admin,
            notif_type=NotifType.CLAIM,
            title=f'New claim on "{post.title}"',
            body=body,
            data=_claim_data(claim),
        )


def notify_claimant_received(claim) -> None:
    if claim.claimant is None:
        return
    create_notification(
        recipient=claim.claimant,
        notif_type=NotifType.CLAIM,
        title="Your claim was sent to the admins",
        body=(
            f'An admin will review your claim on "{claim.post.title}" and tell you which '
            "administration office to go to for the handover."
        ),
        data=_claim_data(claim),
        send_email_copy=False,
    )


def notify_claim_directed(claim) -> None:
    """Send the owner and the finder to the office the admin chose."""
    title = claim.post.title
    office = claim.office.full_label
    note = f"\n\nAdmin note: {claim.admin_note}" if claim.admin_note else ""
    owner, finder = claim_parties(claim)
    if owner is not None:
        create_notification(
            recipient=owner,
            notif_type=NotifType.HANDOVER_READY,
            title=f'Collect "{title}" at {claim.office.name}',
            body=(
                f'An admin arranged the handover of "{title}" at {office}. Bring your institute ID card: '
                f"the office checks the item is yours before handing it over.{note}"
            ),
            data=_claim_data(claim),
        )
    if finder is not None:
        create_notification(
            recipient=finder,
            notif_type=NotifType.HANDOVER_READY,
            title=f'Hand "{title}" in at {claim.office.name}',
            body=(
                f'An admin arranged the handover of "{title}" at {office}. If you still have the item, '
                f"please hand it in there; the office will give it to its owner.{note}"
            ),
            data=_claim_data(claim),
        )


def notify_claim_handed_over(claim) -> None:
    title = claim.post.title
    where = f" at {claim.office.name}" if claim.office else ""
    owner, finder = claim_parties(claim)
    if owner is not None:
        create_notification(
            recipient=owner,
            notif_type=NotifType.CLAIM,
            title="Item handed over: case resolved",
            body=f'"{title}" was handed over to you{where}. The case is resolved and removed from the public feed.',
            data=_claim_data(claim),
        )
    if finder is not None:
        create_notification(
            recipient=finder,
            notif_type=NotifType.CLAIM,
            title="Thank you: the item reached its owner",
            body=f'"{title}" was handed over to its owner{where}. The case is resolved and removed from the public feed.',
            data=_claim_data(claim),
        )


def notify_claim_rejected(claim) -> None:
    if claim.claimant is None:
        return
    note = f"\n\nAdmin note: {claim.admin_note}" if claim.admin_note else ""
    create_notification(
        recipient=claim.claimant,
        notif_type=NotifType.CLAIM,
        title="Your claim was not accepted",
        body=f'Your claim on "{claim.post.title}" was closed.{note}',
        data=_claim_data(claim),
    )
