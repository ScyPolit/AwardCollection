import hashlib
import json
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from .initial_assets import MARKER, install_initial_assets
from .models import AuditEvent, CertificateFont, Competition, Department, SystemSetting, Template, TemplateVersion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class InitialAssetsTests(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'assets'
        self.root.mkdir()
        self.media = Path(temporary.name) / 'media'
        override = override_settings(INITIAL_ASSETS_ENABLED=False, INITIAL_ASSETS_DIR=self.root, MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.font_bytes = b'isolated-font-fixture-no-glyph-rendering'
        self.font_id = hashlib.sha256(self.font_bytes).hexdigest()
        (self.root / 'font.ttf').write_bytes(self.font_bytes)
        self.canvas = {'page': {'width': 842, 'height': 595},
                       'layers': [{'type': 'seal', 'department': 6, 'x': 500, 'y': 400, 'size': 80}]}
        self.manifest = {'format': 'awardcollection-initial-assets', 'version': 1,
            'departments': [{'code': '001', 'name': '初始部门'}],
            'fonts': [{'id': self.font_id, 'sha256': self.font_id, 'name': '初始字体', 'file': 'font.ttf', 'license': 'fixture'}],
            'templates': [{'key': 'standard', 'name': '标准模板', 'department': '001', 'file': 'canvas.json',
                           'seal_departments': {'6': '001'}}]}
        self.write_bundle()

    def write_bundle(self):
        canvas_bytes = json.dumps(self.canvas).encode()
        (self.root / 'canvas.json').write_bytes(canvas_bytes)
        self.manifest['templates'][0]['sha256'] = hashlib.sha256(canvas_bytes).hexdigest()
        (self.root / 'manifest.json').write_text(json.dumps(self.manifest), encoding='utf-8')

    def owner(self):
        return get_user_model().objects.create_superuser('root', password='local-test-password')

    def test_fresh_install_waits_for_superuser_then_initializes_after_creation(self):
        with override_settings(INITIAL_ASSETS_ENABLED=True):
            self.assertEqual(install_initial_assets(optional=True)['status'], 'waiting_for_superuser')
            self.assertFalse(SystemSetting.objects.filter(key=MARKER).exists())
            with self.captureOnCommitCallbacks(execute=True):
                owner = self.owner()
        template = Template.objects.get()
        self.assertTrue(template.published)
        self.assertEqual(template.created_by, owner)
        self.assertEqual(CertificateFont.objects.get().created_by, owner)
        self.assertEqual(template.versions.get().canvas['layers'][0]['department'], template.department_id)
        self.assertNotEqual(template.department_id, 6)

    def test_restart_does_not_duplicate_or_restore_admin_edits(self):
        owner = self.owner()
        password = owner.password
        result = install_initial_assets()
        template = Template.objects.get()
        version = template.versions.get()
        version.canvas = {'edited': True}
        version.save()
        template.published = False
        template.save()
        CertificateFont.objects.update(active=False)
        for _ in range(2):
            self.assertEqual(install_initial_assets()['status'], 'already_installed')
        self.assertEqual(Template.objects.count(), 1)
        self.assertEqual(TemplateVersion.objects.count(), 1)
        self.assertEqual(CertificateFont.objects.count(), 1)
        self.assertFalse(CertificateFont.objects.get().active)
        self.assertFalse(Template.objects.get().published)
        self.assertEqual(TemplateVersion.objects.get().canvas, {'edited': True})
        self.assertEqual(get_user_model().objects.get().password, password)
        self.assertFalse(Competition.objects.exists())
        self.assertEqual(AuditEvent.objects.filter(action='system.initial_assets_installed').count(), 1)
        self.assertEqual(result['fonts'], [self.font_id])

    def test_explicit_department_mapping_preserves_existing_department(self):
        self.owner()
        department = Department.objects.create(name='本地甲部门', code='TEST-A')
        install_initial_assets(department_map={'001': 'TEST-A'})
        self.assertEqual(Department.objects.count(), 1)
        self.assertEqual(Template.objects.get().department, department)
        self.assertEqual(TemplateVersion.objects.get().canvas['layers'][0]['department'], department.pk)
        self.assertEqual(Department.objects.get().name, '本地甲部门')

    def test_identical_preexisting_template_is_reused(self):
        owner = self.owner()
        department = Department.objects.create(name='初始部门', code='001')
        template = Template.objects.create(name='标准模板', department=department, created_by=owner, published=False)
        canvas = json.loads(json.dumps(self.canvas))
        canvas['layers'][0]['department'] = department.pk
        previous = TemplateVersion.objects.create(template=template, number=3, canvas=canvas)
        result = install_initial_assets()
        self.assertEqual(result['templates'], [template.pk])
        self.assertEqual(TemplateVersion.objects.get().pk, previous.pk)
        self.assertFalse(Template.objects.get().published)

    def test_existing_edited_template_is_never_overwritten(self):
        owner = self.owner()
        department = Department.objects.create(name='初始部门', code='001')
        template = Template.objects.create(name='标准模板', department=department, created_by=owner)
        original = TemplateVersion.objects.create(template=template, number=1, canvas={'existing': True})
        install_initial_assets()
        self.assertEqual(Template.objects.count(), 2)
        original.refresh_from_db()
        self.assertEqual(original.canvas, {'existing': True})
        self.assertTrue(Template.objects.filter(name='标准模板（初始版）').exists())

    def test_tampered_font_is_rejected_before_writing(self):
        self.owner()
        (self.root / 'font.ttf').write_bytes(b'tampered')
        with self.assertRaises(CommandError):
            install_initial_assets()
        self.assertFalse(Department.objects.exists())
        self.assertFalse(CertificateFont.objects.exists())
        self.assertFalse(Template.objects.exists())
        self.assertFalse(self.media.exists())

    def test_invalid_canvas_rolls_back_database_and_new_files(self):
        self.owner()
        self.canvas['page']['width'] = -1
        self.write_bundle()
        with self.assertRaises(ValueError):
            install_initial_assets()
        self.assertFalse(Department.objects.exists())
        self.assertFalse(CertificateFont.objects.exists())
        self.assertFalse(SystemSetting.objects.filter(key=MARKER).exists())
        self.assertEqual(list(self.media.rglob('*.ttf')), [])

    def test_normal_user_does_not_trigger_install_and_missing_bundle_is_optional(self):
        with override_settings(INITIAL_ASSETS_ENABLED=True):
            with self.captureOnCommitCallbacks(execute=True):
                get_user_model().objects.create_user('ordinary')
            self.assertFalse(Template.objects.exists())
            with override_settings(INITIAL_ASSETS_DIR=self.root / 'not-packaged'):
                self.assertEqual(install_initial_assets(optional=True)['status'], 'not_packaged')

    def test_resource_path_cannot_escape_bundle(self):
        self.owner()
        self.manifest['fonts'][0]['file'] = '../outside.ttf'
        self.write_bundle()
        with self.assertRaises(CommandError):
            install_initial_assets()
        self.assertFalse(CertificateFont.objects.exists())
