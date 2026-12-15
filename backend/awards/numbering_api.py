"""Rule administration and read-only estimates for competition managers."""

import re
from types import SimpleNamespace

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .models import AuditEvent, Department, NumberRule
from .numbering import (
    FILENAMES,
    RULE_FIELDS,
    award_fields,
    configuration,
    download_stem,
    format_number,
    numbers,
)
from .permissions import is_department_admin, is_owner
from .scopes import managed_departments


class RuleSerializer(serializers.ModelSerializer):
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.filter(deleted_at=None), required=False, allow_null=True
    )
    filename = serializers.ChoiceField(choices=FILENAMES, default="number")
    version = serializers.RegexField(r"^[1-9]\d{0,4}\.(0|[1-9]\d{0,4})$", max_length=11)
    start = serializers.IntegerField(min_value=1, max_value=999999999999, default=1)

    class Meta:
        model = NumberRule
        fields = ("id", *RULE_FIELDS, "department", "status", "selectable", "is_default", "updated_at")
        read_only_fields = ("status", "is_default")
        validators = []

    def validate_pattern(self, value):
        return re.sub(r"(?<![A-Z])AC(?![A-Z])", "{SCHOOL}", value.upper())

    def validate(self, attrs):
        obj = NumberRule(**attrs)
        try:
            sample_rule(obj)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return attrs


def sample_rule(rule):
    config = configuration(
        rule,
        event="ICAN",
        year=timezone.localdate().year,
        session=10,
        department=rule.department.code.upper() if rule.department_id else "CXCY",
    )
    award = next(iter(rule.award_codes), "一等奖")
    fields = award_fields(config, award)
    for name in rule.award_codes:
        format_number(config, award_fields(config, name), rule.start)
    examples = [
        format_number(config, fields, value)
        for value in range(rule.start, rule.start + 3)
        if value < 10 ** int(re.search(r"SEQ:(\d+)", rule.pattern)[1])
    ]
    row = SimpleNamespace(award_name=award, team_name="星火团队", members=["张明", "李欣", "王浩"])
    return {"examples": examples, "filename": download_stem(config, examples[0], row, set()) + ".pdf"}


def require_admin(user):
    if not user.is_superuser:
        raise PermissionDenied("只有超管可以管理证书编号规则")


def allowed_rules(user):
    qs = NumberRule.objects.filter(status="published").filter(
        Q(department=None) | Q(department__deleted_at=None)
    )
    if user.is_superuser:
        return qs
    if not (is_department_admin(user) or is_owner(user)):
        return qs.none()
    qs = qs.filter(selectable=True)
    if not is_owner(user):
        qs = qs.filter(Q(department=None) | Q(department__in=managed_departments(user)))
    return qs


def rule_list(qs):
    return RuleSerializer(qs.order_by("-is_default", "name", "-created_at"), many=True).data


@api_view(["GET"])
def choices(request):
    return Response(rule_list(allowed_rules(request.user)))


def audit(user, rule, action):
    AuditEvent.objects.create(
        actor=user,
        action=f"number_rule.{action}",
        object_type="NumberRule",
        object_id=str(rule.pk),
        detail={
            "name": rule.name,
            "version": rule.version,
            "pattern": rule.pattern,
            "status": rule.status,
            "is_default": rule.is_default,
        },
    )


@api_view(["GET", "POST"])
def rules(request):
    require_admin(request.user)
    if request.method == "GET":
        return Response(rule_list(NumberRule.objects.all()))
    return save_rule(request)


@api_view(["PATCH", "PUT"])
def rule_detail(request, pk):
    require_admin(request.user)
    return save_rule(request, pk)


@transaction.atomic
def save_rule(request, pk=None):
    if not isinstance(request.data, dict):
        raise ValidationError({"detail": "规则参数无效"})
    # Serialize default changes and publication against other administrators.
    all_rules = list(NumberRule.objects.select_for_update().order_by("pk"))
    obj = next((item for item in all_rules if item.pk == pk), None)
    if pk and not obj:
        raise ValidationError({"detail": "找不到对应规则"})
    action = request.data.get("action", "draft")
    if action in ("disable", "enable", "default"):
        if not obj or obj.status == "draft":
            raise ValidationError({"detail": "请先发布规则"})
        if action == "disable":
            if obj.is_default:
                raise ValidationError({"detail": "请先设置其他全校默认规则"})
            obj.status = "disabled"
        if action == "enable":
            obj.status = "published"
    elif action in ("draft", "publish"):
        if obj and obj.status != "draft":
            raise ValidationError({"detail": "已发布版本不可修改，请另建版本"})
        serializer = RuleSerializer(obj, data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            obj = serializer.save(status="published" if action == "publish" else "draft")
        except IntegrityError as exc:
            raise ValidationError({"detail": "该规则名称和版本号已存在"}) from exc
    else:
        raise ValidationError({"detail": "未知规则操作"})
    if action == "default" or (action == "publish" and request.data.get("is_default") is True):
        if obj.department_id or obj.status != "published" or not obj.selectable:
            raise ValidationError({"detail": "默认规则须为全校可选的已发布规则"})
        NumberRule.objects.filter(is_default=True).exclude(pk=obj.pk).update(is_default=False)
        obj.is_default = True
    obj.save()
    audit(request.user, obj, action)
    return Response(RuleSerializer(obj).data, status=200 if pk else 201)


class PreviewInput(serializers.Serializer):
    number_rule = serializers.IntegerField(min_value=1)
    event_code = serializers.CharField(max_length=16, allow_blank=True, default="")
    event_year = serializers.IntegerField(min_value=1900, max_value=9999)
    event_session = serializers.IntegerField(min_value=1, max_value=9999, allow_null=True, default=None)
    number_department = serializers.IntegerField(min_value=1, allow_null=True, default=None)
    filename = serializers.ChoiceField(choices=FILENAMES, allow_blank=True, default="")
    count = serializers.IntegerField(min_value=1, max_value=5000, default=1)
    award_name = serializers.CharField(max_length=160, allow_blank=True, default="")


@api_view(["POST"])
def preview(request):
    if not isinstance(request.data, dict):
        raise ValidationError({"detail": "预览参数无效"})
    try:
        if "rule" in request.data:
            require_admin(request.user)
            serializer = RuleSerializer(data=request.data["rule"])
            serializer.is_valid(raise_exception=True)
            return Response(sample_rule(NumberRule(**serializer.validated_data)))
        serializer = PreviewInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        rule = get_object_or_404(allowed_rules(request.user), pk=data["number_rule"])
        departments = Department.objects.filter(deleted_at=None)
        if not (request.user.is_superuser or is_owner(request.user)):
            departments = departments.filter(pk__in=managed_departments(request.user))
        pk = data["number_department"]
        department = get_object_or_404(departments, pk=pk).code.upper() if pk else ""
        config = configuration(
            rule,
            event=data["event_code"].upper(),
            year=data["event_year"],
            session=data["event_session"],
            department=department,
            filename=data["filename"],
        )
        award = data["award_name"] or next(iter(rule.award_codes), "一等奖")
        estimates = numbers(config, [(i, award) for i in range(data["count"])])
        row = SimpleNamespace(award_name=award, team_name="星火团队", members=["张明", "李欣", "王浩"])
        return Response(
            {
                "examples": [estimates[0], estimates[data["count"] - 1]],
                "filename": download_stem(config, estimates[0], row, set()) + ".pdf",
            }
        )
    except ValueError as exc:
        return Response({"error": str(exc)})
    except ValidationError as exc:
        errors = exc.detail
        if isinstance(errors, dict):
            errors = next(iter(errors.values()))
        return Response({"error": str(errors[0] if isinstance(errors, list) else errors)})
