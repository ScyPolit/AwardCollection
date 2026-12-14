"""Chromium regression; opt in with PPT_RENDER_URL pointing to the built editor."""
import copy
import io
import os
from unittest import skipUnless

from django.test import SimpleTestCase
from openpyxl import Workbook

from .ppt_renderer import BrowserRenderer
from .services import HEADERS, parse_excel


class AwardImportCompatibilityTests(SimpleTestCase):
    def test_template_accepts_fifty_teams_with_three_to_five_members(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = '获奖名单'
        sheet.append(HEADERS)
        names = ['张子涵', '陈思远', '李沐阳', '王诗涵', '赵欣怡']
        for index in range(50):
            # All four separators supported by the supplied Excel template.
            separator = ['、', '，', ',', '\n'][index % 4]
            sheet.append([separator.join(names[:3 + index % 3]), '一等奖', f'测试团队{index + 1}',
                          '创新项目', '创新类', '王老师、赵老师', '测试数据'])
        workbook.create_sheet('填写说明').append(['每支团队一行，成员使用顿号、逗号或换行分隔。'])
        stream = io.BytesIO()
        workbook.save(stream)
        stream.seek(0)
        rows, errors = parse_excel(stream)
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 50)
        for index, row in enumerate(rows):
            self.assertEqual(row['source_row'], index + 2)
            self.assertEqual(row['members'], names[:3 + index % 3])
            self.assertEqual(row['teachers'], ['王老师', '赵老师'])


@skipUnless(os.getenv('PPT_RENDER_URL'), 'Requires the built editor renderer URL')
class RendererAutoFitTests(SimpleTestCase):
    def test_many_distinct_teams_do_not_inherit_previous_shrink_factors(self):
        canvas = {
            'engine': 'pptist', 'page': {'width': 842, 'height': 595}, 'slideIndex': 0,
            'presentation': {'viewportSize': 1000, 'viewportRatio': 595 / 842,
                'slides': [{'id': 'autofit-slide', 'elements': [{
                    'id': 'members-regression', 'type': 'text', 'left': 129, 'top': 213,
                    'width': 573, 'height': 55, 'rotate': 0, 'inset': [0, 0, 0, 0],
                    'fixedHeight': True, 'lineHeight': 1.35, 'awardAutoFit': True,
                    'defaultFontName': 'AC_hei', 'defaultColor': '#1f2937',
                    'content': '<p><span style="font-family:AC_hei;font-size:31px">{{members}}</span>'
                               '<span style="font-family:AC_hei;font-size:24px">同学：</span></p>',
                }]}]},
        }
        names = [surname + given for surname in ['张', '陈', '李', '王', '刘', '赵', '周', '吴', '徐', '孙']
                 for given in ['子涵', '思远', '沐阳', '诗涵', '宇轩', '欣怡', '嘉宁', '泽宇', '若溪', '明轩']]
        rows = [{'source_row': index + 2,
                 'values': {'members': '、'.join(names[(index * 5 + offset) % len(names)]
                                                for offset in range(3 + index % 3))}}
                for index in range(50)]
        self.assertEqual(len({row['values']['members'] for row in rows}), 50)
        renderer = BrowserRenderer()
        try:
            self.assertEqual(renderer.preflight(canvas, [], rows), [])
            self.assertEqual(renderer.preflight(canvas, [], rows), [])
            for _ in range(3):
                renderer.page.evaluate('values=>window.certFill(values)', rows[2]['values'])
                renderer.page.evaluate('values=>window.certFill(values)', rows[0]['values'])
            # Horizontal overflow must also trigger fitting, even when only one line is high.
            wide = copy.deepcopy(canvas)
            element = wide['presentation']['slides'][0]['elements'][0]
            element.update(width=300, height=150)
            element['content'] = '<p style="white-space:nowrap"><span style="font-family:AC_hei;font-size:31px">{{members}}</span></p>'
            line = [{'source_row': 2, 'values': {'members': '张子涵陈思远李沐阳王诗涵刘宇轩赵欣怡'}}]
            self.assertEqual(renderer.preflight(wide, [], line), [])
            # Explicitly disabling fitting still rejects overflow.
            element['awardAutoFit'] = False
            errors = renderer.preflight(wide, [], line)
            self.assertEqual(len(errors), 1)
            self.assertIn('字段文本超出文本框', errors[0]['error'])
        finally:
            renderer.close()
