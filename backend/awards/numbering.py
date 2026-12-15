"""Certificate numbering shared by previews, approvals, file delivery and issuance."""

import hashlib
import re
import json

from django.db import IntegrityError, transaction
from django.db.models import Value
from django.db.models.functions import Replace, Upper
from django.utils import timezone

from .models import AwardBatch, Certificate, CertificateSequence, NumberRule

SCHOOL = "USTH"
FILENAMES = (
    "number",
    "number_team",
    "event_award_team",
    "number_members",
    "year_event_award_team",
    "number_award_team",
)
RESET_FIELDS = {
    "continuous": (),
    "year": (),
    "department": ("DEPT",),
    "event": ("EVENT",),
    "session": ("EVENT", "SESSION"),
    "batch": ("EVENT", "BATCH"),
    "award": ("EVENT", "AWARD"),
}
FIELDS = {"SCHOOL", "YYYY", "YY", "MM", "DD", "DEPT", "EVENT", "SESSION", "BATCH", "AWARD", "CHECK"}
TOKEN = re.compile(r"\{([A-Z]+|SEQ:(?:[1-9]|1[0-2]))\}")
COMPACT = Upper(Replace("number", Value("-"), Value("")))
RULE_FIELDS = ("name", "version", "pattern", "reset", "start", "year_source", "award_codes", "filename")


def validate_pattern(rule):
    pattern = rule.pattern
    tokens = TOKEN.findall(pattern)
    literals = TOKEN.sub("", pattern)
    if not re.fullmatch("[A-Z0-9-]*", literals) or set(t for t in tokens if ":" not in t) - FIELDS:
        raise ValueError("请使用已支持的占位符、英文字母、数字和短横线")
    if pattern.startswith("-") or pattern.endswith("-") or "--" in pattern:
        raise ValueError("短横线只能作为字段之间的分隔符")
    seq = [t for t in tokens if t.startswith("SEQ:")]
    if len(seq) != 1:
        raise ValueError("需要且只能有一个流水号，位数为 1 至 12，例如 {SEQ:4}")
    if rule.reset not in RESET_FIELDS or rule.year_source not in ("event", "issue"):
        raise ValueError("请选择有效的重置方式和年份来源")
    if rule.reset not in ("continuous", "session") and not {"YYYY", "YY"}.intersection(tokens):
        raise ValueError("按年重置的规则必须包含年份")
    for field in RESET_FIELDS[rule.reset]:
        if field not in tokens:
            raise ValueError("所选重置方式要求编号包含 {" + field + "}")
    if "AWARD" in tokens and not rule.award_codes:
        raise ValueError("请配置奖项和对应代码")
    if not isinstance(rule.award_codes, dict) or len(rule.award_codes) > 100:
        raise ValueError("奖项代码映射最多 100 项")
    for k, v in rule.award_codes.items():
        if (
            not k.strip()
            or k != k.strip()
            or len(k) > 160
            or not isinstance(v, str)
            or v == "AC"
            or not re.fullmatch("[A-Z0-9]{1,12}", v)
        ):
            raise ValueError("请检查奖项名称，代码限 1 至 12 位大写字母或数字")
    if len(set(rule.award_codes.values())) != len(rule.award_codes):
        raise ValueError("各奖项代码不能重复")
    if not 1 <= rule.start < 10 ** int(seq[0][4:]):
        raise ValueError("起始值必须大于 0 且不超过流水号位数")


def configuration(
    rule, *, event="", year=None, session=None, department="", batch=None, filename="", today=None
):
    today = today or timezone.localdate()
    if rule is None:  # Older clients, fixtures and approvals predating the rule catalogue.
        rule = NumberRule(
            name="全校通用规则",
            version="1.0",
            pattern="{YYYY}{SCHOOL}{SEQ:8}",
            reset="year",
            year_source="issue",
        )
    validate_pattern(rule)
    mode = filename or rule.filename
    if mode not in FILENAMES:
        raise ValueError("请选择有效的下载命名方式")
    if event and (not re.fullmatch("[A-Z0-9]{1,16}", event) or event == "AC"):
        raise ValueError("赛事代码限 1 至 16 位大写字母或数字，学校代码请使用 USTH")
    if ("{EVENT}" in rule.pattern or "event" in mode) and not event:
        raise ValueError("请填写赛事代码")
    if "{DEPT}" in rule.pattern and (not re.fullmatch("[A-Z0-9-]{1,24}", department) or department == "AC"):
        raise ValueError("请选用代码为英文字母、数字或短横线的编号部门")
    if "{SESSION}" in rule.pattern and not session:
        raise ValueError("请填写赛事届次")
    if rule.year_source == "event" and not year:
        raise ValueError("请填写赛事所属年份")
    year = today.year if rule.year_source == "issue" else year
    fields = dict(
        SCHOOL=SCHOOL,
        YYYY=str(year),
        YY=str(year)[-2:],
        MM=f"{today.month:02}",
        DD=f"{today.day:02}",
        EVENT=event,
        SESSION=str(session or ""),
        DEPT=department,
        BATCH=f"{batch or 1:02}",
    )
    return {
        **{k: getattr(rule, k) for k in RULE_FIELDS},
        "rule_id": rule.pk,
        "fields": fields,
        "filename": mode,
    }


def for_version(version):
    """Only drafts follow the competition. Submitted approvals retain their signed snapshot."""
    if version.integrity_hmac or version.submitted_at:
        frozen = (
            version.frozen_numbering
            if hasattr(version, "frozen_numbering")
            else version.snapshot.get("numbering")
        )
        return frozen or configuration(None, today=version.created_at.date())
    competition = version.batch.competition
    rule = competition.number_rule
    department = competition.number_department
    if rule:
        if rule.status != "published":
            raise ValueError("竞赛编号规则已停用，请在竞赛管理重新选择")
        for pk in {rule.department_id, competition.number_department_id} - {None}:
            if not version.required_departments.filter(department_id=pk, department__deleted_at=None).exists():
                raise ValueError("批次盖章部门与编号规则不匹配，请重新配置竞赛编号")
    ordinal = None
    if rule and "{BATCH}" in rule.pattern:
        ordinal = AwardBatch.objects.filter(competition=competition, pk__lte=version.batch_id).count()
    return configuration(
        rule,
        event=competition.event_code,
        year=competition.event_year,
        session=competition.event_session,
        department=department.code.upper() if department else "",
        batch=ordinal,
        filename=competition.filename,
    )


def revision(config):
    """Compare the terms shown to the submitter without claiming a sequence number."""
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def award_fields(config, name):
    fields = config["fields"]
    if "{AWARD}" not in config["pattern"]:
        return fields
    code = config["award_codes"].get(name.strip())
    if not code:
        raise ValueError(f"奖项“{name}”未配置编号代码，请检查奖项或更换规则")
    return {**fields, "AWARD": code}


def series(config, fields):
    mode = config["reset"]
    if mode == "continuous":
        return 0, "continuous"
    year = int(fields["YYYY"])
    if mode == "year":
        return year, "school"
    if mode == "session":
        year = 0
    parts = [fields[k] for k in RESET_FIELDS[mode]]
    return year, ":".join([mode, *parts])


def format_number(config, fields, value):
    def substitute(match):
        field = match[1]
        if field.startswith("SEQ:"):
            width = int(field[4:])
            if value >= 10**width:
                raise ValueError(f"{width} 位流水号容量不足，请发布位数更长的版本")
            return str(value).zfill(width)
        return "#" if field == "CHECK" else fields[field]

    number = TOKEN.sub(substitute, config["pattern"])
    if "#" in number:
        check = int.from_bytes(hashlib.sha256(number.encode("ascii")).digest()[:4], "big") % 1296
        alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        number = number.replace("#", alphabet[check // 36] + alphabet[check % 36])
    if not re.fullmatch(r"[A-Z0-9-]{1,32}", number):
        raise ValueError("证书编号最长 32 位，请缩短代码或减少字段")
    return number


@transaction.atomic
def numbers(config, awards, *, reserve=False):
    """Read-only estimates use the same counters. Lock in stable order only at issuance."""
    groups = {}
    entries = []
    for row, name in awards:
        try:
            fields = award_fields(config, name)
        except ValueError as exc:
            raise ValueError(f"第{row}行：{exc}") from exc
        key = series(config, fields)
        groups[key] = None
        entries.append((row, key, fields))
    for year, scope in sorted(groups):
        seq = CertificateSequence.objects.filter(year=year, scope=scope)
        if reserve:
            counter, _ = CertificateSequence.objects.select_for_update().get_or_create(year=year, scope=scope)
        else:
            counter = seq.first()
        groups[year, scope] = max(config["start"], counter.next_value if counter else 1)

    # Distinct patterns and historical records may normalize to the same identifier.
    # Retry in roster order, looking ahead in blocks if a series overlaps older numbers.
    taken = set()
    while True:
        result, used, next_values = {}, set(), groups.copy()
        for row, key, fields in entries:
            while True:
                number = format_number(config, fields, next_values[key])
                next_values[key] += 1
                compact = number.replace("-", "")
                if compact not in used and compact not in taken:
                    break
            used.add(compact)
            result[row] = number
        keys = list(used)
        if taken and len(entries) == 1:
            _, key, fields = entries[0]
            for value in range(next_values[key], next_values[key] + 250):
                try:
                    keys.append(format_number(config, fields, value).replace("-", ""))
                except ValueError:
                    break
        for offset in range(0, len(keys), 500):
            existing = Certificate.objects.annotate(compact=COMPACT).filter(
                compact__in=keys[offset : offset + 500]
            )
            taken.update(existing.values_list("compact", flat=True))
        if used.isdisjoint(taken):
            break
    if reserve:
        for (year, scope), value in next_values.items():
            CertificateSequence.objects.filter(year=year, scope=scope).update(next_value=value)
    return result


def download_stem(config, number, award, used):
    fields = config["fields"]
    team = award.team_name.strip() or number
    mode = config["filename"]
    parts = {
        "number": [number],
        "number_team": [number, team] if team != number else [number],
        "event_award_team": [fields["EVENT"], award.award_name, team],
        "number_members": [number, *map(str, award.members)],
        "year_event_award_team": [fields["YYYY"], fields["EVENT"], award.award_name, team],
        "number_award_team": [number, award.award_name, team] if team != number else [number, award.award_name],
    }[mode]
    stem = re.sub(r'[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]', "_", "-".join(parts))
    stem = stem.encode()[:192].decode(errors="ignore").strip(". ") or number
    if re.fullmatch(r"CON|AUX|PRN|NUL|COM\d|LPT\d", stem, re.I):
        stem = "_" + stem
    stem = stem[:140].rstrip(". ")
    candidate = stem
    n = 0
    while candidate.casefold() in used:
        n += 1
        candidate = f"{stem}-{number}" + (f"-{n}" if n > 1 else "")
    used.add(candidate.casefold())
    return candidate


def prepare_certificates(task):
    """Reserve a batch only after approval. Retries keep the same numbers and names."""
    # Different series can converge after separator removal. The unique index
    # arbitrates that race, and the next transaction skips the winning number.
    for attempt in range(3):
        try:
            with transaction.atomic():
                return _prepare_certificates(task)
        except IntegrityError:
            if attempt == 2:
                raise


def _prepare_certificates(task):
    from .models import GenerationTask

    current = GenerationTask.objects.select_for_update().get(pk=task.pk)
    if current.status != "running" or current.lease_token != task.lease_token:
        raise ValueError("生成任务已失效")
    existing = Certificate.objects.filter(award__version_id=task.version_id)
    used = {(stem or number).casefold() for stem, number in existing.values_list("download_stem", "number")}
    awards = list(task.version.awards.filter(certificate__isnull=True).order_by("source_row"))
    if not awards:
        return
    config = task.version.snapshot.get("numbering") or configuration(None, today=task.version.created_at.date())
    allocated = numbers(config, [(a.source_row, a.award_name) for a in awards], reserve=True)
    pending = []
    for award in awards:
        number = allocated[award.source_row]
        pending.append(
            Certificate(award=award, number=number, download_stem=download_stem(config, number, award, used))
        )
    Certificate.objects.bulk_create(pending, batch_size=250)
