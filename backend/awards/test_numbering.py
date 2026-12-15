from concurrent.futures import ThreadPoolExecutor
from datetime import date

from django.db import close_old_connections, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import tests as fixtures
from .integrity import verify
from .models import Certificate, CertificateSequence, NumberRule, TeamAward
from .numbering import configuration, download_stem, numbers, prepare_certificates
from .prepared import key_for
from .services import claim_task, decide, emergency_issue, submit_batch
from .verification import find_certificate


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class NumberingTests(TestCase):
    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        self.client = APIClient()
        self.client.force_authenticate(self.superuser)
        self.rules = "/api/v1/number-rules/"
        self.event = self.batch.competition
        self.url = f"/api/v1/competitions/{self.event.pk}/"
        self.standard = NumberRule.objects.get(is_default=True)
        self.awards = NumberRule.objects.get(reset="award")
        self.payload = dict(
            name="测试规则",
            version="1.0",
            pattern="{SCHOOL}-{YYYY}-{EVENT}-{SEQ:4}",
            reset="event",
            year_source="event",
            action="publish",
        )

    def choose(self, **changes):
        data = dict(number_rule=self.standard.pk, event_code="ican", event_year=2026)
        response = self.client.patch(self.url, {**data, **changes}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.event.refresh_from_db()

    def test_lifecycle_and_roles(self):
        self.assertEqual(len(self.client.get(self.rules).data), 4)
        draft = self.client.post(self.rules, {**self.payload, "action": "draft"}, format="json")
        self.assertEqual(draft.status_code, 201, draft.data)
        url = f"{self.rules}{draft.data['id']}/"
        for user in [self.owner, self.admin_a]:
            self.client.force_authenticate(user)
            self.assertEqual(self.client.post(self.rules, self.payload, format="json").status_code, 403)
            self.assertEqual(self.client.get(self.rules).status_code, 403)
            self.assertEqual(self.client.put(url, self.payload, format="json").status_code, 403)
            self.assertEqual(len(self.client.get(self.rules + "choices/").data), 4)
            self.assertEqual(
                self.client.patch(self.url, {"number_rule": draft.data["id"]}, format="json").status_code, 400
            )
        self.client.force_authenticate(self.superuser)
        published = self.client.put(url, {**self.payload, "is_default": True}, format="json")
        self.assertTrue(published.data["is_default"], published.data)
        self.assertEqual(self.client.put(url, self.payload, format="json").status_code, 400)
        self.assertEqual(self.client.put(url, {"action": "disable"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.rules, self.payload, format="json").status_code, 400)
        self.assertEqual(
            self.client.post(self.rules, {**self.payload, "version": "1.1"}, format="json").status_code, 201
        )
        self.assertEqual(
            self.client.put(
                f"{self.rules}{self.standard.pk}/", {"action": "default"}, format="json"
            ).status_code,
            200,
        )
        self.assertEqual(self.client.put(url, {"action": "disable"}, format="json").data["status"], "disabled")
        self.assertEqual(self.client.put(url, {"action": "enable"}, format="json").data["status"], "published")

    def test_competition_rules_and_department_scope(self):
        dept = self.departments[0]
        scoped = self.client.post(self.rules, {**self.payload, "department": dept.pk}, format="json").data
        private = self.client.post(
            self.rules, {**self.payload, "version": "1.1", "selectable": False}, format="json"
        ).data
        self.client.force_authenticate(self.owner)
        self.choose(number_rule=scoped["id"])
        self.assertEqual(self.event.event_code, "ICAN")
        self.assertEqual(
            self.client.patch(self.url, {"number_rule": private["id"]}, format="json").status_code, 400
        )
        other = {
            "name": "第二项赛事",
            "departments": [self.departments[1].pk],
            "event_year": 2026,
            "number_rule": scoped["id"],
            "event_code": "OTHER",
        }
        create = "/api/v1/competitions/"
        self.assertEqual(self.client.post(create, other, format="json").status_code, 400)
        other.update(number_rule=self.standard.pk, event_code="ican")
        self.assertEqual(self.client.post(create, other, format="json").status_code, 400)
        other["event_year"] = 2027
        self.assertEqual(self.client.post(create, other, format="json").status_code, 201)
        self.client.force_authenticate(self.admin_b)
        self.assertNotIn(scoped["id"], [r["id"] for r in self.client.get(self.rules + "choices/").data])

    def test_preview_does_not_reserve_numbers_or_accept_invalid_rules(self):
        response = self.client.post(
            self.rules + "preview/",
            {"number_rule": self.standard.pk, "event_code": "ICAN", "event_year": 2026, "count": 5000},
            format="json",
        )
        self.assertEqual(response.data["examples"], ["2026-ICAN-0001", "2026-ICAN-5000"])
        self.assertFalse(CertificateSequence.objects.exists())
        for pattern in (
            "{YYYY}-{EVENT}",
            "{EVENT}-{SEQ:1}",
            "../{YYYY}-{EVENT}-{SEQ:3}",
            "{YYYY}-{EVENT}-{SEQ:5}-{SEQ:2}",
            "{YYYY}-{XYZ}-{EVENT}-{SEQ:1}",
            "{YYYY}-{SEQ:1}",
            "{EVENT}-{YYYY}-{SEQ:0}",
        ):
            response = self.client.post(self.rules, {**self.payload, "pattern": pattern}, format="json")
            self.assertEqual(response.status_code, 400, pattern)
        legacy = {**self.payload, "pattern": "{YYYY}-AC-{EVENT}-{SEQ:4}"}
        converted = self.client.post(self.rules + "preview/", {"rule": legacy}, format="json")
        self.assertIn("-USTH-ICAN-", converted.data["examples"][0])

    def test_fields_checksum_and_counter_capacity(self):
        rule = NumberRule(
            pattern="{YY}{MM}{DD}-{DEPT}-{EVENT}-{SESSION}-{BATCH}-{SEQ:2}-{CHECK}", reset="batch", start=99
        )
        config = configuration(
            rule, event="ICAN", department="A", session=9, year=2025, batch=2, today=date(2026, 12, 15)
        )
        self.assertRegex(numbers(config, [(2, "")])[2], r"^251215-A-ICAN-9-02-99-[0-9A-Z]{2}$")
        with self.assertRaisesRegex(ValueError, "容量不足"):
            numbers(config, [(2, ""), (3, "")])
        self.assertFalse(CertificateSequence.objects.exists())

    def test_snapshot_stale_selection_approval_retries_and_award_ranges(self):
        self.client.force_authenticate(self.owner)
        self.choose()
        old_key = key_for("batch_preview", self.version.pk)
        overview = f"/api/v1/batches/{self.batch.pk}/detail/"
        revision = self.client.get(overview).data["configuration"]["numbering"]["revision"]
        self.choose(number_rule=self.awards.pk, filename="number_award_team")
        self.assertNotEqual(old_key, key_for("batch_preview", self.version.pk))
        with self.assertRaisesRegex(ValueError, "编号设置已变化"):
            submit_batch(self.batch.pk, self.owner, expected_numbering=revision)
        for row, name in [(3, "二等奖"), (4, "一等奖")]:
            TeamAward.objects.create(
                version=self.version,
                source_row=row,
                award_name=name,
                members=["李明"],
                last_edited_by=self.owner,
            )
        version = submit_batch(self.batch.pk, self.owner)
        self.choose(event_code="NEW")
        self.awards.status = "disabled"
        self.awards.save()
        verify(version)
        info = self.client.get(overview).data["configuration"]["numbering"]
        self.assertTrue(info["locked"])
        self.assertEqual(info["sample"], "2026-ICAN-A-0001")
        self.assertFalse(CertificateSequence.objects.exists())
        for approval, admin in zip(
            version.required_departments.order_by("department_id"), [self.admin_a, self.admin_b]
        ):
            decide(approval.pk, admin, "approved")
        task = claim_task()
        prepare_certificates(task)
        prepare_certificates(task)
        certificates = Certificate.objects.order_by("award__source_row")
        self.assertEqual(
            list(certificates.values_list("number", flat=True)),
            ["2026-ICAN-A-0001", "2026-ICAN-B-0001", "2026-ICAN-A-0002"],
        )
        self.assertEqual(certificates.first().download_stem, "2026-ICAN-A-0001-一等奖-测试专用团队")
        self.assertEqual(CertificateSequence.objects.get(scope="award:ICAN:A").next_value, 3)

    def test_unknown_award_stops_submission_and_emergency_issue(self):
        self.choose(number_rule=self.awards.pk)
        self.award.award_name = "创新奖"
        self.award.save()
        with self.assertRaisesRegex(ValueError, "第2行.*创新奖"):
            submit_batch(self.batch.pk, self.owner)
        with self.assertRaisesRegex(ValueError, "创新奖"):
            emergency_issue(self.batch.pk, self.superuser, "测试", "Test-Pass-2026")
        self.assertFalse(CertificateSequence.objects.exists())

    def test_voided_numbers_and_compact_lookup(self):
        previous = Certificate.objects.create(
            award=self.award, number="2026ICAN0001", status="void", published_at=timezone.now()
        )
        self.assertEqual(find_certificate("2026-ican-0001"), previous)
        config = configuration(self.standard, event="ICAN", year=2026)
        self.assertEqual(numbers(config, [(2, ""), (3, "")]), {2: "2026-ICAN-0002", 3: "2026-ICAN-0003"})

    def test_filesystem_safe_duplicate_names(self):
        config = configuration(self.standard, event="ICAN", year=2026, filename="event_award_team")
        self.award.team_name = "../星火\\组"
        taken = set()
        first = download_stem(config, "2026-ICAN-0001", self.award, taken)
        second = download_stem(config, "2026-ICAN-0002", self.award, taken)
        self.assertNotIn("/", first)
        self.assertNotIn("\\", first)
        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith("2026-ICAN-0002"))


class NumberConcurrencyTests(TransactionTestCase):
    def test_parallel_batches_share_the_same_sequence(self):
        if connection.vendor != "postgresql":
            self.skipTest("Requires PostgreSQL row locking")
        rule = NumberRule(name="标准", pattern="{YYYY}-{EVENT}-{SEQ:4}", reset="event")
        config = configuration(rule, event="ICAN", year=2026)

        def reserve(_):
            close_old_connections()
            try:
                with transaction.atomic():
                    return list(numbers(config, [(i, "") for i in range(20)], reserve=True).values())
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(reserve, range(6)))
        self.assertEqual(
            sorted(n for batch in results for n in batch), [f"2026-ICAN-{i:04}" for i in range(1, 121)]
        )
