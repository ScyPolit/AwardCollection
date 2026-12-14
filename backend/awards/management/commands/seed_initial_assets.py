import json
from django.core.management.base import BaseCommand, CommandError
from awards.initial_assets import install_initial_assets


class Command(BaseCommand):
    help = 'Add packaged initial templates and fonts once; never reset existing data or credentials'

    def add_arguments(self, parser):
        parser.add_argument('--if-available', action='store_true', help='Startup mode: skip absent resources or users')
        parser.add_argument('--superuser-id', type=int)
        parser.add_argument('--department-map', action='append', default=[], metavar='SOURCE=TARGET_CODE')

    def handle(self, *args, **options):
        aliases = {}
        for value in options['department_map']:
            if value.count('=') != 1 or not all(value.split('=')):
                raise CommandError('部门映射格式为 SOURCE=TARGET_CODE')
            source, target = value.split('=')
            aliases[source] = target
        result = install_initial_assets(owner_id=options['superuser_id'], department_map=aliases,
                                        optional=options['if_available'])
        self.stdout.write(json.dumps(result, ensure_ascii=False))
