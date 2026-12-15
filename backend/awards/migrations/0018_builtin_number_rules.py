from django.db import migrations


def install_rules(apps, schema_editor):
    Rule = apps.get_model("awards", "NumberRule")
    Competition = apps.get_model("awards", "Competition")
    common = Rule.objects.create(
        name="全校通用规则",
        version="1.0",
        pattern="{YYYY}{SCHOOL}{SEQ:8}",
        reset="year",
        year_source="issue",
        status="published",
    )
    Rule.objects.create(
        name="校赛标准规则",
        version="1.0",
        pattern="{YYYY}-{EVENT}-{SEQ:4}",
        reset="event",
        status="published",
        is_default=True,
    )
    Rule.objects.create(
        name="部门专属规则",
        version="1.0",
        pattern="{YYYY}-{DEPT}-{EVENT}-{SEQ:4}",
        reset="event",
        status="published",
    )
    Rule.objects.create(
        name="奖项分类规则",
        version="1.0",
        pattern="{YYYY}-{EVENT}-{AWARD}-{SEQ:4}",
        reset="award",
        status="published",
        award_codes={
            "特等奖": "S",
            "一等奖": "A",
            "二等奖": "B",
            "三等奖": "C",
            "优秀奖": "D",
            "优秀指导教师": "T",
            "优秀组织奖": "O",
        },
    )
    Competition.objects.filter(number_rule=None).update(number_rule=common)


class Migration(migrations.Migration):
    dependencies = [("awards", "0017_certificate_number_rules")]
    operations = [migrations.RunPython(install_rules, migrations.RunPython.noop)]
