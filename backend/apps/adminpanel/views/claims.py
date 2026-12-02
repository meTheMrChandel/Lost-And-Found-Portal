"""
adminpanel/views/claims.py — Claims on live posts, and the offices where handovers happen.
"""

from django.db.models import Q
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, OpenApiParameter

from apps.accounts.permissions import IsCampusAdmin
from apps.adminpanel.serializers import (
    AdminClaimActionSerializer,
    AdminClaimSerializer,
    AdminHandoverOfficeSerializer,
)
from apps.posts.claims import direct_claim, hand_over_claim, reject_claim
from apps.posts.models import Claim, HandoverOffice


def _claims():
    return Claim.objects.select_related(
        "claimant", "office", "handled_by", "post", "post__category", "post__author", "post__handover_office"
    ).prefetch_related("post__images")


class AdminClaimListView(APIView):
    """
    GET /api/v1/adminpanel/claims/?status=open|pending|directed|handed_over|rejected|all
    Every claim with the claimant's and the reporter's full details (Staff only).
    """

    permission_classes = [IsCampusAdmin]

    @extend_schema(
        parameters=[
            OpenApiParameter(name="status", description="open (default), all, or a claim status", required=False, type=str),
            OpenApiParameter(name="search", description="Item, claimant name, email or registration no.", required=False, type=str),
        ],
        responses={200: AdminClaimSerializer(many=True)},
    )
    def get(self, request):
        claims = _claims()
        status_param = (request.query_params.get("status") or "open").lower()
        if status_param == "open":
            claims = claims.filter(status__in=Claim.OPEN_STATUSES)
        elif status_param != "all":
            claims = claims.filter(status=status_param)

        search = (request.query_params.get("search") or "").strip()
        if search:
            claims = claims.filter(
                Q(post__title__icontains=search)
                | Q(claimant__full_name__icontains=search)
                | Q(claimant__email__icontains=search)
                | Q(claimant__registration_number__icontains=search)
            )
        return Response(
            {"success": True, "data": AdminClaimSerializer(claims, many=True).data},
            status=status.HTTP_200_OK,
        )


class AdminClaimActionView(APIView):
    """
    POST /api/v1/adminpanel/claims/<id>/action/
      {"action": "DIRECT", "office": <office id>, "note": "..."}  send both people to an office
      {"action": "HANDED_OVER", "note": "..."}                    the office handed it over: post resolved
      {"action": "REJECT", "note": "why"}                         close the claim
    """

    permission_classes = [IsCampusAdmin]

    @extend_schema(request=AdminClaimActionSerializer, responses={200: AdminClaimSerializer})
    def post(self, request, pk):
        claim = _claims().filter(pk=pk).first()
        if claim is None:
            raise NotFound("Claim not found.")

        serializer = AdminClaimActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        note = serializer.validated_data.get("note", "").strip()

        if action == "DIRECT":
            direct_claim(claim, serializer.validated_data["office"], request.user, note)
            message = f"Both people were sent to {claim.office.name}."
        elif action == "HANDED_OVER":
            claim = hand_over_claim(claim, request.user, note)
            message = "Handover recorded. The report is resolved and off the public feed."
        else:
            reject_claim(claim, request.user, note)
            message = "Claim rejected and the claimant notified."

        claim = _claims().get(pk=claim.pk)
        return Response(
            {"success": True, "message": message, "data": AdminClaimSerializer(claim).data},
            status=status.HTTP_200_OK,
        )


class AdminHandoverOfficeListView(APIView):
    """
    GET  /api/v1/adminpanel/offices/   every office, inactive ones included
    POST /api/v1/adminpanel/offices/   add an office
    """

    permission_classes = [IsCampusAdmin]

    @extend_schema(responses={200: AdminHandoverOfficeSerializer(many=True)})
    def get(self, request):
        offices = HandoverOffice.objects.all()
        return Response(
            {"success": True, "data": AdminHandoverOfficeSerializer(offices, many=True).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=AdminHandoverOfficeSerializer, responses={201: AdminHandoverOfficeSerializer})
    def post(self, request):
        serializer = AdminHandoverOfficeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        office = serializer.save()
        return Response(
            {"success": True, "data": AdminHandoverOfficeSerializer(office).data},
            status=status.HTTP_201_CREATED,
        )


class AdminHandoverOfficeDetailView(APIView):
    """
    PATCH  /api/v1/adminpanel/offices/<id>/   edit an office, or set is_active to hide it
    DELETE /api/v1/adminpanel/offices/<id>/   remove an office no report or claim uses
    """

    permission_classes = [IsCampusAdmin]

    def _get(self, pk):
        office = HandoverOffice.objects.filter(pk=pk).first()
        if office is None:
            raise NotFound("Office not found.")
        return office

    @extend_schema(request=AdminHandoverOfficeSerializer, responses={200: AdminHandoverOfficeSerializer})
    def patch(self, request, pk):
        office = self._get(pk)
        serializer = AdminHandoverOfficeSerializer(office, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"success": True, "data": serializer.data}, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        office = self._get(pk)
        if office.found_posts.exists() or office.claims.exists():
            raise ValidationError(
                "Reports or claims already name this office. Turn it off instead so their history stays intact."
            )
        office.delete()
        return Response({"success": True, "message": "Office removed."}, status=status.HTTP_200_OK)
