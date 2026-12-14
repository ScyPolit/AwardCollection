"""Extract only templates, department identities and fonts from a private seed."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def package(source, output):
    output = Path(output)
    if output.exists():
        raise ValueError('输出目录已存在，请检查现有资源，不会覆盖')
    files = {}
    with zipfile.ZipFile(source) as archive:
        source_manifest = json.loads(archive.read('manifest.json'))
        raw = archive.read('data.json')
        if source_manifest.get('format') != 'awardcollection-production-seed' or hashlib.sha256(raw).hexdigest() != source_manifest['data_sha256']:
            raise ValueError('生产初始化包格式或摘要不正确')
        records = json.loads(raw)
        departments = {r['pk']: r['fields'] for r in records if r['model'] == 'awards.department'}
        templates = {r['pk']: r['fields'] for r in records if r['model'] == 'awards.template'}
        manifest = {'format': 'awardcollection-initial-assets', 'version': 1, 'private': True,
                    'departments': [], 'fonts': [], 'templates': []}
        used_departments = set()
        for record in records:
            if record['model'] == 'awards.certificatefont':
                fields = record['fields']
                content = archive.read('media/' + fields['file'])
                digest = hashlib.sha256(content).hexdigest()
                if digest != str(record['pk']):
                    raise ValueError('字体文件摘要不正确')
                path = 'fonts/' + digest + '.ttf'
                files[path] = content
                manifest['fonts'].append({'id': digest, 'file': path, 'sha256': digest,
                                          'name': fields['name'], 'license': fields['license_note']})
            elif record['model'] == 'awards.templateversion':
                fields = record['fields']
                template = templates[fields['template']]
                canvas = fields['canvas']
                bindings = {}

                def find(value):
                    if isinstance(value, dict):
                        department = value.get('awardSealDepartment')
                        if value.get('type') == 'seal':
                            department = value.get('department')
                        if department is not None:
                            bindings[str(department)] = departments[int(department)]['code']
                            used_departments.add(int(department))
                        for item in value.values():
                            find(item)
                    elif isinstance(value, list):
                        for item in value:
                            find(item)

                find(canvas)
                used_departments.add(template['department'])
                path = f"templates/template-{fields['template']}.json"
                files[path] = canonical(canvas)
                manifest['templates'].append({'key': f"school-template-{fields['template']}",
                    'name': template['name'], 'file': path, 'department': departments[template['department']]['code'],
                    'seal_departments': bindings, 'sha256': hashlib.sha256(files[path]).hexdigest()})
        manifest['departments'] = [{'code': departments[pk]['code'], 'name': departments[pk]['name']}
                                   for pk in sorted(used_departments)]
        if not manifest['templates']:
            raise ValueError('没有找到初始模板')
    output.mkdir(parents=True)
    for name, content in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    (output / 'manifest.json').write_bytes(canonical(manifest))
    return {'templates': len(manifest['templates']), 'fonts': len(manifest['fonts']), 'output': str(output)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'backend/initial-assets/private')
    args = parser.parse_args()
    print(json.dumps(package(args.source, args.output), ensure_ascii=False))
