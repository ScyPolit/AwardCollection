"""Add private deployment defaults once, without changing existing business data."""
import copy
import hashlib
import json
import logging
from pathlib import Path
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.db import transaction

from .models import AuditEvent, CertificateFont, Department, SystemSetting, Template, TemplateVersion

MARKER = 'initial_assets_v1'
logger = logging.getLogger(__name__)


def checked_file(root, name, checksum, limit):
    if not isinstance(name, str) or '\\' in name or Path(name).is_absolute() or '..' in Path(name).parts:
        raise CommandError('初始资源文件路径无效')
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > limit:
        raise CommandError('初始资源文件缺失、过大或超出资源目录')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != checksum:
        raise CommandError('初始资源文件摘要校验失败')
    return data


def remap_canvas(value, departments):
    if isinstance(value, dict):
        if 'awardSealDepartment' in value:
            value['awardSealDepartment'] = departments[str(value['awardSealDepartment'])]
        if value.get('type') == 'seal' and 'department' in value:
            value['department'] = departments[str(value['department'])]
        for item in value.values():
            remap_canvas(item, departments)
    elif isinstance(value, list):
        for item in value:
            remap_canvas(item, departments)


def install_initial_assets(*, owner_id=None, department_map=None, optional=False):
    root = Path(settings.INITIAL_ASSETS_DIR).resolve()
    if optional and not settings.INITIAL_ASSETS_ENABLED:
        return {'status': 'disabled'}
    manifest_path = root / 'manifest.json'
    if not manifest_path.is_file():
        if optional:
            return {'status': 'not_packaged'}
        raise CommandError('未找到私有初始资源包')
    if manifest_path.stat().st_size > 1024 * 1024:
        raise CommandError('初始资源清单过大')
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    if manifest.get('format') != 'awardcollection-initial-assets' or manifest.get('version') != 1:
        raise CommandError('初始资源包格式或版本无效')
    digest = hashlib.sha256(raw).hexdigest()
    owners = get_user_model().objects.filter(is_superuser=True, is_active=True)
    owner = owners.filter(pk=owner_id).first() if owner_id else owners.order_by('pk').first()
    if owner is None:
        if optional:
            return {'status': 'waiting_for_superuser'}
        raise CommandError('请先创建有效的超级管理员')
    # Validate every input before creating database rows or copying files.
    font_data = {font['id']: checked_file(root, font['file'], font['sha256'], 40 * 1024 * 1024)
                 for font in manifest['fonts']}
    for font in manifest['fonts']:
        if font['id'] != font['sha256']:
            raise CommandError('初始字体编号与摘要不一致')
    canvases = {item['key']: json.loads(checked_file(root, item['file'], item['sha256'], 16 * 1024 * 1024))
                for item in manifest['templates']}
    created_files = []
    try:
        with transaction.atomic():
            marker, _ = SystemSetting.objects.get_or_create(key=MARKER, defaults={'value': {}})
            marker = SystemSetting.objects.select_for_update().get(pk=marker.pk)
            if marker.value.get('status') == 'installed':
                if marker.value.get('manifest_sha256') != digest:
                    raise CommandError('已安装的初始资源包与当前包不同，请使用新的资源版本')
                return {**marker.value, 'status': 'already_installed'}
            departments = {}
            aliases = department_map or {}
            for item in manifest['departments']:
                code = aliases.get(item['code'], item['code'])
                if item['code'] in aliases:
                    department = Department.objects.filter(code=code, deleted_at__isnull=True).first()
                    if department is None:
                        raise CommandError('映射的目标部门不存在或已删除')
                else:
                    department, _ = Department.objects.get_or_create(code=code, defaults={'name': item['name']})
                    if department.deleted_at is not None:
                        raise CommandError('初始资源所属部门已归档，不会自动恢复')
                departments[item['code']] = department
            font_ids = []
            media = Path(settings.MEDIA_ROOT).resolve()
            directory = media / 'protected/font-library/initial'
            if not directory.resolve().is_relative_to(media):
                raise CommandError('初始字体目录超出媒体目录')
            directory.mkdir(parents=True, exist_ok=True)
            for spec in manifest['fonts']:
                font_ids.append(spec['id'])
                existing = CertificateFont.objects.filter(pk=spec['id']).first()
                if existing:
                    continue
                target = directory / (spec['id'] + '.ttf')
                if target.exists():
                    if hashlib.sha256(target.read_bytes()).hexdigest() != spec['sha256']:
                        raise CommandError('已有字体文件摘要不符，不会覆盖')
                else:
                    temporary = target.with_suffix('.' + uuid.uuid4().hex + '.tmp')
                    try:
                        temporary.write_bytes(font_data[spec['id']])
                        temporary.replace(target)
                    finally:
                        temporary.unlink(missing_ok=True)
                    created_files.append(target)
                CertificateFont.objects.create(sha256=spec['id'], name=spec['name'], active=True,
                    file=target.relative_to(media).as_posix(), license_note=spec['license'], created_by=owner)
            template_ids = []
            from .fonts import validate_canvas
            for spec in manifest['templates']:
                canvas = copy.deepcopy(canvases[spec['key']])
                remap_canvas(canvas, {old: departments[code].pk for old, code in spec['seal_departments'].items()})
                canvas = validate_canvas(canvas)
                department = departments[spec['department']]
                # Reuse an identical pre-existing private seed; never replace an edited layout.
                template = next((item for item in Template.objects.filter(name=spec['name'], department=department, deleted_at__isnull=True)
                                 if (latest := item.versions.order_by('-number').first()) and latest.canvas == canvas), None)
                if template is None:
                    name = spec['name']
                    if Template.objects.filter(name=name, department=department, deleted_at__isnull=True).exists():
                        name = name[:150] + '（初始版）'
                    template = Template.objects.create(name=name, department=department, created_by=owner,
                                                       published=True, scope=Template.Scope.DEPARTMENT)
                    TemplateVersion.objects.create(template=template, number=1, canvas=canvas)
                template_ids.append(template.pk)
            result = {'status': 'installed', 'manifest_sha256': digest, 'templates': template_ids,
                      'fonts': font_ids, 'departments': {key: value.pk for key, value in departments.items()}}
            marker.value = result
            marker.save(update_fields=['value', 'updated_at'])
            AuditEvent.objects.create(actor=owner, action='system.initial_assets_installed', object_type='SystemSetting',
                                      object_id=MARKER, detail=result)
            return result
    except Exception:
        for path in created_files:
            path.unlink(missing_ok=True)
        raise


def on_superuser_created(sender, instance, created, raw=False, using='default', **kwargs):
    if raw or not created or not instance.is_superuser or not instance.is_active or not settings.INITIAL_ASSETS_ENABLED:
        return

    def install():
        try:
            install_initial_assets(owner_id=instance.pk, optional=True)
        except Exception:
            logger.exception('初始模板与字体安装失败；账号已保留，可运行 seed_initial_assets 重试')

    transaction.on_commit(install, using=using)
