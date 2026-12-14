#!/usr/bin/env python3
"""bilicmtcrawl 核心逻辑回归测试（离线）。

运行：python -m unittest discover -s tests -v

约束：不联网、不读 bilicookie.txt、不写入仓库 out/。
所有涉及目录创建的用例都把 bilicmtcrawl.OUT_ROOT 指向临时目录。
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import bilicmtcrawl as m  # noqa: E402

REPO_OUT = os.path.join(REPO_ROOT, 'out')


def _snapshot(path):
    """目录内容快照；目录不存在时返回 None。"""
    try:
        return sorted(os.listdir(path))
    except FileNotFoundError:
        return None


_OUT_BEFORE = None


def setUpModule():
    global _OUT_BEFORE
    _OUT_BEFORE = _snapshot(REPO_OUT)


def tearDownModule():
    """整个模块跑完后，确认真实 out/ 未被测试污染。"""
    after = _snapshot(REPO_OUT)
    if after != _OUT_BEFORE:
        raise AssertionError(
            f'测试期间仓库 out/ 内容发生变化：{_OUT_BEFORE!r} -> {after!r}')


class TestOutRoot(unittest.TestCase):
    """A 组：resolve_out_root 的优先级与路径解析。"""

    def setUp(self):
        self._saved_env = os.environ.get('BILI_OUT')
        os.environ.pop('BILI_OUT', None)

    def tearDown(self):
        if self._saved_env is None:
            os.environ.pop('BILI_OUT', None)
        else:
            os.environ['BILI_OUT'] = self._saved_env

    def test_default_is_script_dir_out(self):
        self.assertEqual(m.DEFAULT_OUT_DIR, os.path.join(REPO_ROOT, 'out'))
        self.assertEqual(m.resolve_out_root(), m.DEFAULT_OUT_DIR)

    def test_cli_beats_env(self):
        os.environ['BILI_OUT'] = '/tmp/env_dir'
        self.assertEqual(m.resolve_out_root('/tmp/cli_dir'), '/tmp/cli_dir')

    def test_env_used_without_cli(self):
        os.environ['BILI_OUT'] = '/tmp/env_dir'
        self.assertEqual(m.resolve_out_root(), '/tmp/env_dir')

    def test_blank_values_fall_back_to_default(self):
        os.environ['BILI_OUT'] = '   '
        self.assertEqual(m.resolve_out_root('  '), m.DEFAULT_OUT_DIR)

    def test_relative_path_resolved_against_cwd(self):
        saved = os.getcwd()
        tmp = tempfile.gettempdir()
        try:
            os.chdir(tmp)
            self.assertEqual(m.resolve_out_root('rel/out'),
                             os.path.join(os.getcwd(), 'rel', 'out'))
        finally:
            os.chdir(saved)

    def test_tilde_expanded(self):
        self.assertEqual(m.resolve_out_root('~/bilidata'),
                         os.path.abspath(os.path.expanduser('~/bilidata')))


class TestDirNaming(unittest.TestCase):
    """B 组：目录名清洗与输出目录创建。"""

    def setUp(self):
        self._saved_root = m.OUT_ROOT
        self._tmp = tempfile.TemporaryDirectory()
        m.OUT_ROOT = self._tmp.name

    def tearDown(self):
        m.OUT_ROOT = self._saved_root
        self._tmp.cleanup()

    def test_illegal_chars_replaced(self):
        self.assertEqual(m.sanitize_dirname('a/b:c*d?"e<f>g|h'),
                         'a_b_c_d__e_f_g_h')

    def test_trailing_dots_and_spaces_stripped(self):
        self.assertEqual(m.sanitize_dirname('标题...  '), '标题')

    def test_blank_title_returns_empty(self):
        self.assertEqual(m.sanitize_dirname('   '), '')

    def test_truncates_to_max_len(self):
        self.assertEqual(len(m.sanitize_dirname('评' * 80)), 60)

    def test_keeps_grapheme_intact_for_variation_selector(self):
        out = m.sanitize_dirname('❤️' * 40, 60)
        self.assertEqual(out, '❤️' * 30)
        self.assertEqual(len(out), 60)

    def test_keeps_zwj_sequence_intact(self):
        """ZWJ 家族 emoji 截断后仍应是完整字素簇。"""
        family = '👨‍👩‍👧‍👦'
        self.assertEqual(m.sanitize_dirname(family * 20, 60), family * 8)

    def test_ensure_output_dir_created_under_out_root(self):
        path = m.ensure_output_dir('测试: 标题', 'BV1xx411c7mD')
        self.assertEqual(path, os.path.join(self._tmp.name, '测试_ 标题'))
        self.assertTrue(os.path.isdir(path))

    def test_ensure_output_dir_falls_back_to_bvid(self):
        path = m.ensure_output_dir('   ', 'BV1xx411c7mD')
        self.assertEqual(path, os.path.join(self._tmp.name, 'BV1xx411c7mD_视频'))

    def test_ensure_output_dir_reuses_existing(self):
        first = m.ensure_output_dir('同标题', 'BV1xx411c7mD')
        marker = os.path.join(first, 'keep.txt')
        with open(marker, 'w', encoding='utf-8') as f:
            f.write('x')
        second = m.ensure_output_dir('同标题', 'BV1xx411c7mD')
        self.assertEqual(first, second)
        self.assertTrue(os.path.exists(marker), '复用目录不应清空旧文件')


class TestParsers(unittest.TestCase):
    """C 组：不依赖网络的纯解析函数。"""

    def test_parse_cookie(self):
        self.assertEqual(m.parse_cookie('a=1; b=2=3; ; c='),
                         {'a': '1', 'b': '2=3', 'c': ''})

    def test_get_mixin_key_golden(self):
        # 黄金值取自 v3.3.15 实测输出，用于发现置换表/取位逻辑被改动
        orig = ('7cd084941338484aae1ad9425b84077c'
                '4932caff0ff746eab6f01bf08b70ac45')
        self.assertEqual(m.get_mixin_key(orig),
                         'ea1db124af3c7062474693fa704f4ff8')

    def test_extract_message(self):
        self.assertEqual(m.extract_message({'content': {'message': 'hi'}}), 'hi')
        self.assertEqual(m.extract_message({'content': 'raw'}), 'raw')
        self.assertEqual(m.extract_message({}), '')

    def test_extract_pictures_completes_protocol(self):
        pic = {'img_src': '//i0.hdslb.com/a.jpg', 'img_width': 100}
        pictures, urls = m.extract_pictures({'content': {'pictures': [pic]}})
        self.assertEqual(pictures[0]['img_src'], 'https://i0.hdslb.com/a.jpg')
        self.assertEqual(pictures[0]['img_width'], 100)
        self.assertEqual(urls, ['https://i0.hdslb.com/a.jpg'])

    def test_extract_pictures_without_content_dict(self):
        self.assertEqual(m.extract_pictures({'content': 'no'}), ([], []))

    def test_extract_bvid_pure_and_link(self):
        self.assertEqual(m.extract_bvid('BV1xx411c7mD'), 'BV1xx411c7mD')
        self.assertEqual(
            m.extract_bvid('https://www.bilibili.com/video/BV1xx411c7mD?p=1'),
            'BV1xx411c7mD')

    def test_extract_bvid_incomplete_returns_none(self):
        self.assertIsNone(m.extract_bvid('BV1xx'))

    def test_extract_root_rpid_three_forms(self):
        self.assertEqual(m.extract_root_rpid('comment_root_id=12345'), 12345)
        self.assertEqual(
            m.extract_root_rpid(
                'https://www.bilibili.com/video/BV1xx411c7mD#reply67890'),
            67890)
        self.assertEqual(m.extract_root_rpid('98765'), 98765)
        self.assertIsNone(m.extract_root_rpid('abc'))


class TestCheckpoint(unittest.TestCase):
    """D 组：检查点读写（本地文件，不联网）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, 'checkpoint.json')

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_then_load_roundtrip(self):
        data = {'page': 3, 'comments': [{'rpid': 1, 'message': '你好'}],
                'truncated': False}
        m.save_checkpoint(self.path, data)
        self.assertTrue(os.path.exists(self.path))
        self.assertEqual(m.load_checkpoint(self.path), data)

    def test_load_missing_returns_none(self):
        self.assertIsNone(m.load_checkpoint(self.path))

    def test_load_corrupted_returns_none(self):
        with open(self.path, 'w', encoding='utf-8') as f:
            f.write('{not json')
        self.assertIsNone(m.load_checkpoint(self.path))


class TestWbi(unittest.TestCase):
    """Wbi 签名：冻结时间后可复现。"""

    def test_signature_fields_and_filtering(self):
        with mock.patch.object(m.time, 'time', return_value=1700000000):
            out = m.encWbi({'z': 'b', 'a': 'x!y'}, 'k' * 32, 's' * 32)
        self.assertEqual(out['wts'], '1700000000')   # 签名前值统一转字符串
        self.assertEqual(out['a'], 'xy')          # ! 被过滤
        self.assertRegex(out['w_rid'], r'^[0-9a-f]{32}$')

    def test_signature_changes_with_params(self):
        with mock.patch.object(m.time, 'time', return_value=1700000000):
            a = m.encWbi({'a': '1'}, 'k' * 32, 's' * 32)
            b = m.encWbi({'a': '2'}, 'k' * 32, 's' * 32)
        self.assertNotEqual(a['w_rid'], b['w_rid'])


class TestCommentParsing(unittest.TestCase):
    """parse_comment：API 字段 → 统一格式。"""

    def test_full_item(self):
        raw = {
            'rpid': 111, 'root': 0, 'parent': 0, 'like': 7,
            'ctime': 1700000000, 'rcount': 3,
            'member': {'uname': '张三', 'mid': 42,
                       'level_info': {'current_level': 5}},
            'content': {'message': 'hi',
                        'pictures': [{'img_src': '//x/y.jpg'}]},
        }
        c = m.parse_comment(raw, oid=9)
        self.assertEqual(c['rpid'], 111)
        self.assertEqual(c['oid'], 9)
        self.assertEqual(c['type'], 1)
        self.assertEqual(c['uid'], '42')
        self.assertEqual(c['level'], 5)
        self.assertEqual(c['message'], 'hi')
        self.assertEqual(c['pic_urls'], ['https://x/y.jpg'])
        self.assertFalse(c['is_top'])

    def test_missing_fields_use_defaults(self):
        c = m.parse_comment({}, oid=1)
        self.assertEqual(c['rpid'], 0)
        self.assertEqual(c['uname'], '')
        self.assertEqual(c['uid'], '')
        self.assertEqual(c['level'], 0)
        self.assertEqual(c['message'], '')
        self.assertEqual(c['pictures'], [])
        self.assertEqual(c['like'], 0)

    def test_top_flag_passed_through(self):
        self.assertTrue(m.parse_comment({'rpid': 1}, 1, is_top=True)['is_top'])


class TestReplyTree(unittest.TestCase):
    """build_reply_tree：父子关系、孤儿、按时间排序。"""

    def setUp(self):
        self.root = {'rpid': 1, 'ctime': 100}
        self.replies = [
            {'rpid': 3, 'parent': 2, 'ctime': 30},
            {'rpid': 2, 'parent': 1, 'ctime': 20},
            {'rpid': 4, 'parent': 999, 'ctime': 40},
            {'rpid': 5, 'parent': 1, 'ctime': 10},
        ]

    def test_children_sorted_and_nested(self):
        tree = m.build_reply_tree(self.root, self.replies)
        self.assertEqual([c['rpid'] for c in tree['children']], [5, 2, 4])
        self.assertEqual([c['rpid'] for c in tree['children'][1]['children']], [3])

    def test_orphan_attached_to_root(self):
        tree = m.build_reply_tree(self.root, self.replies)
        self.assertIn(4, [c['rpid'] for c in tree['children']])


class TestTextRendering(unittest.TestCase):
    """树形 / 扁平文本输出。"""

    def setUp(self):
        self.root = {'rpid': 1, 'uname': 'UP', 'level': 6,
                     'ctime': 1700000000, 'message': 'root',
                     'pic_urls': [], 'rcount': 2}
        self.replies = [
            {'rpid': 2, 'parent': 1, 'uname': 'A', 'message': 'r2',
             'ctime': 1700000010, 'like': 1, 'pic_urls': []},
            {'rpid': 3, 'parent': 2, 'uname': 'B', 'message': 'r3',
             'ctime': 1700000020, 'like': 0, 'pic_urls': []},
        ]
        self.tree = m.build_reply_tree(self.root, self.replies)

    def test_tree_lines_markers(self):
        joined = '\n'.join(m.tree_to_text_lines(self.tree))
        self.assertIn('⭐ 根评论 [UP]', joined)
        self.assertIn('└── [A]', joined)
        self.assertIn('[B]', joined)

    def test_flat_lines_depth_labels(self):
        joined = '\n'.join(m.flat_to_text_lines(self.root, self.replies))
        self.assertIn('[二级] [A]', joined)
        self.assertIn('[三级+] [B]', joined)


class TestTruncateAndEta(unittest.TestCase):
    """safe_truncate 与 _fmt_eta。"""

    def test_safe_truncate_short_and_long(self):
        self.assertEqual(m.safe_truncate('abc', 10), 'abc')
        self.assertEqual(m.safe_truncate('a' * 20, 5), 'aaaaa...')

    def test_safe_truncate_keeps_zwj_cluster(self):
        family = '👨‍👩‍👧‍👦'
        self.assertEqual(m.safe_truncate(family * 20, 60),
                         family * 8 + '...')

    def test_fmt_eta(self):
        self.assertEqual(m._fmt_eta(45), '45s')
        self.assertEqual(m._fmt_eta(200), '3m20s')
        self.assertEqual(m._fmt_eta(3900), '1h05m')
        self.assertEqual(m._fmt_eta(-5), '0s')


class TestReplyJournal(unittest.TestCase):
    """楼中楼增量检查点（JSONL）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cp = os.path.join(self._tmp.name, 'checkpoint.json')

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_and_load_two_floors(self):
        m._append_reply_journal(self.cp, 111, [{'rpid': 1}])
        m._append_reply_journal(self.cp, 222, [{'rpid': 2}])
        done, replies, truncated, partial = m._load_reply_journal(self.cp)
        self.assertEqual(done, {111, 222})
        self.assertEqual([r['rpid'] for r in replies], [1, 2])
        self.assertEqual(truncated, set())
        self.assertEqual(partial, set())

    def test_partial_floor_is_not_done(self):
        m._append_reply_journal(self.cp, 111, [{'rpid': 1}], partial=True)
        m._append_reply_journal(self.cp, 222, [{'rpid': 2}])
        done, replies, truncated, partial = m._load_reply_journal(self.cp)
        self.assertEqual(done, {222})
        self.assertEqual(partial, {111})
        self.assertEqual([r['rpid'] for r in replies], [1, 2])

    def test_later_complete_record_overrides_partial(self):
        m._append_reply_journal(self.cp, 111, [{'rpid': 1}], partial=True)
        m._append_reply_journal(self.cp, 111, [{'rpid': 1}, {'rpid': 2}])
        done, replies, truncated, partial = m._load_reply_journal(self.cp)
        self.assertEqual(done, {111})
        self.assertEqual(partial, set())
        self.assertEqual([r['rpid'] for r in replies], [1, 2])

    def test_corrupted_last_line_is_skipped(self):
        m._append_reply_journal(self.cp, 111, [{'rpid': 1}])
        with open(m._reply_journal_path(self.cp), 'a', encoding='utf-8') as f:
            f.write('{broken\n')
        done, replies, truncated, partial = m._load_reply_journal(self.cp)
        self.assertEqual(done, {111})
        self.assertEqual(len(replies), 1)
        self.assertEqual(truncated, set())
        self.assertEqual(partial, set())

    def test_legacy_record_warns_and_stays_done(self):
        """旧版日志（无 partial 字段）：仍按已完成处理，但给出提示。"""
        path = m._reply_journal_path(self.cp)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'rpid': 111, 'replies': [{'rpid': 1}]}) + '\n')
            f.write(json.dumps({'rpid': 222, 'replies': []}) + '\n')
        out = io.StringIO()
        with redirect_stdout(out):
            done, replies, _truncated, partial = m._load_reply_journal(self.cp)
        self.assertEqual(done, {111, 222})
        self.assertEqual(partial, set())
        text = out.getvalue()
        self.assertIn('旧版本', text)
        self.assertIn('2 个楼层', text)
        self.assertIn(path, text)

    def test_new_records_do_not_warn(self):
        m._append_reply_journal(self.cp, 111, [{'rpid': 1}])
        out = io.StringIO()
        with redirect_stdout(out):
            m._load_reply_journal(self.cp)
        self.assertEqual(out.getvalue(), '')


class TestInfoMd(unittest.TestCase):
    """view.md 生成与备注追加。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.view = {
            'code': 0, 'message': '0',
            'data': {
                'title': 'T', 'desc': 'a|b', 'bvid': 'BV1',
                'duration': 125, 'pubdate': 0,
                'owner': {'name': 'UP', 'mid': 7},
                'stat': {'view': 100},
            },
        }
        self.info = {'title': 'T', 'bvid': 'BV1xx411c7mD', 'aid': 9}

    def tearDown(self):
        self._tmp.cleanup()

    def read(self):
        with open(os.path.join(self.dir, 'view.md'), encoding='utf-8') as f:
            return f.read()

    def test_write_overview_and_raw_json(self):
        with redirect_stdout(io.StringIO()):
            m.save_view_info_md(self.dir, self.view, self.info)
        content = self.read()
        self.assertIn('# 视频信息：T', content)
        self.assertIn('`BV1xx411c7mD`', content)
        self.assertIn('2分5秒', content)
        self.assertIn('a\\|b', content)
        self.assertIn('"code": 0', content)

    def test_append_note_and_missing_file(self):
        m.append_info_md_note(self.dir, '没文件时不应创建')
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'view.md')))

        with redirect_stdout(io.StringIO()):
            m.save_view_info_md(self.dir, self.view, self.info)
        m.append_info_md_note(self.dir, '截断说明')
        self.assertIn('## 本次抓取备注', self.read())
        self.assertIn('截断说明', self.read())

    def test_multiple_notes_share_one_section(self):
        with redirect_stdout(io.StringIO()):
            m.save_view_info_md(self.dir, self.view, self.info)
        m.append_info_md_note(self.dir, '第一条')
        m.append_info_md_note(self.dir, '第二条')
        content = self.read()
        self.assertEqual(content.count('## 本次抓取备注'), 1)
        self.assertIn('第一条', content)
        self.assertIn('第二条', content)


class TestOutputFiles(unittest.TestCase):
    """模式 1/2 落盘：文件名、统计、TXT 标记。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.comments = [
            {'rpid': 1, 'root': 0, 'uname': 'A', 'uid': '1', 'level': 3,
             'message': 'm1', 'ctime': 100, 'like': 1, 'parent': 0,
             'pic_urls': [], 'is_top': True},
            {'rpid': 2, 'root': 1, 'uname': 'B', 'uid': '2', 'level': 1,
             'message': 'm2', 'ctime': 200, 'like': 0, 'parent': 1,
             'pic_urls': ['https://x/1.jpg'], 'is_top': False},
        ]

    def tearDown(self):
        self._tmp.cleanup()

    def test_files_and_stats(self):
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000000'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(self.comments, {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time')
        json_path = os.path.join(self.dir, 'comments_BV1_time_20260101_000000.json')
        txt_path = os.path.join(self.dir, 'comments_BV1_time_20260101_000000.txt')
        self.assertTrue(os.path.exists(json_path))
        self.assertTrue(os.path.exists(txt_path))

        with open(json_path, encoding='utf-8') as f:
            data = json.load(f)
        self.assertEqual(data['stats']['total'], 2)
        self.assertEqual(data['stats']['root'], 1)
        self.assertEqual(data['stats']['sub'], 1)
        self.assertEqual(data['stats']['users'], 2)
        self.assertEqual(data['stats']['pic_total'], 1)
        self.assertEqual(data['stats']['top'], 1)
        self.assertEqual(data['comments'][0]['rpid'], 2)   # 按时间倒序

    def test_txt_markers(self):
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000000'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(self.comments, {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time')
        txt_path = os.path.join(self.dir, 'comments_BV1_time_20260101_000000.txt')
        with open(txt_path, encoding='utf-8') as f:
            content = f.read()
        self.assertIn('[置顶][一级]', content)
        self.assertIn('[楼中楼]', content)
        self.assertIn('🖼 https://x/1.jpg', content)

    def test_output_order_follows_hot_sort(self):
        comments = [
            {'rpid': 1, 'root': 0, 'uname': 'A', 'uid': '1', 'level': 0,
             'message': 'low', 'ctime': 200, 'like': 1, 'rcount': 0, 'parent': 0,
             'pic_urls': [], 'is_top': False},
            {'rpid': 2, 'root': 0, 'uname': 'B', 'uid': '2', 'level': 0,
             'message': 'hot', 'ctime': 100, 'like': 9, 'rcount': 0, 'parent': 0,
             'pic_urls': [], 'is_top': False},
        ]
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000000'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(comments, {'title': 'T'}, 'BV1',
                                 '按热度', self.dir, 'hot')
        with open(os.path.join(self.dir, 'comments_BV1_hot_20260101_000000.json'),
                  encoding='utf-8') as f:
            data = json.load(f)
        # like 倒序，而非 ctime 倒序
        self.assertEqual([c['rpid'] for c in data['comments']], [2, 1])

    def test_output_tag_overrides_crawl_tag(self):
        comments = [
            {'rpid': 1, 'root': 0, 'uname': 'A', 'uid': '1', 'level': 0,
             'message': 'low', 'ctime': 200, 'like': 1, 'rcount': 0, 'parent': 0,
             'pic_urls': [], 'is_top': False},
            {'rpid': 2, 'root': 0, 'uname': 'B', 'uid': '2', 'level': 0,
             'message': 'hot', 'ctime': 100, 'like': 9, 'rcount': 0, 'parent': 0,
             'pic_urls': [], 'is_top': False},
        ]
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000000'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(comments, {'title': 'T'}, 'BV1', '按时间',
                                 self.dir, 'time', output_tag='hot')
        # 文件名仍用抓取标签 time，内容按 output_tag 排序
        path = os.path.join(self.dir, 'comments_BV1_time_20260101_000000.json')
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        self.assertEqual([c['rpid'] for c in data['comments']], [2, 1])
        self.assertEqual(data['sort'], {'crawl': 'time', 'output': 'hot'})

    def test_truncation_block_defaults_false(self):
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000010'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(list(self.comments), {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time')
        path = os.path.join(self.dir, 'comments_BV1_time_20260101_000010.json')
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        self.assertEqual(data['truncation'],
                         {'root': False, 'subreply_rpids': []})

    def test_truncation_block_records_root_and_sorted_rpids(self):
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000011'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(list(self.comments), {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time',
                                 truncation={'root': True,
                                             'subreply_rpids': [333, 111]})
        path = os.path.join(self.dir, 'comments_BV1_time_20260101_000011.json')
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        self.assertEqual(data['truncation'],
                         {'root': True, 'subreply_rpids': [111, 333]})

    def test_union_tag_and_json_block(self):
        info = {'applied': True, 'overlap': 1, 'merged': 3,
                'pools': [{'sort': 'time', 'fetched': 2, 'truncated': True},
                          {'sort': 'hot', 'fetched': 2, 'truncated': True}]}
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000000'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(list(self.comments), {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time', union_info=info)
        path = os.path.join(self.dir, 'comments_BV1_union_20260101_000000.json')
        self.assertTrue(os.path.exists(path))
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        self.assertEqual(data['union'], info)
        with open(path.replace('.json', '.txt'), encoding='utf-8') as f:
            self.assertIn('并集补池', f.read())

    def test_no_union_block_without_union(self):
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000001'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(list(self.comments), {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time')
        path = os.path.join(self.dir, 'comments_BV1_time_20260101_000001.json')
        with open(path, encoding='utf-8') as f:
            self.assertNotIn('union', json.load(f))

    def test_union_block_present_when_skipped(self):
        info = {'applied': False, 'overlap': 0, 'merged': 1,
                'skipped': 'primary_not_truncated',
                'pools': [{'sort': 'time', 'fetched': 1, 'truncated': False}]}
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000002'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(list(self.comments), {'title': 'T'}, 'BV1',
                                 '按时间', self.dir, 'time', union_info=info)
        path = os.path.join(self.dir, 'comments_BV1_time_20260101_000002.json')
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        self.assertFalse(data['union']['applied'])
        self.assertEqual(data['union']['skipped'], 'primary_not_truncated')

    def test_output_order_follows_reply_sort(self):
        comments = [
            {'rpid': 1, 'root': 0, 'uname': 'A', 'uid': '1', 'level': 0,
             'message': 'few', 'ctime': 300, 'like': 0, 'rcount': 1, 'parent': 0,
             'pic_urls': [], 'is_top': False},
            {'rpid': 2, 'root': 0, 'uname': 'B', 'uid': '2', 'level': 0,
             'message': 'many', 'ctime': 100, 'like': 0, 'rcount': 7, 'parent': 0,
             'pic_urls': [], 'is_top': False},
        ]
        with mock.patch.object(m, '_now_ts_tag', return_value='20260101_000000'), \
                redirect_stdout(io.StringIO()):
            m.output_mode1_mode2(comments, {'title': 'T'}, 'BV1',
                                 '按回复数', self.dir, 'reply')
        with open(os.path.join(self.dir, 'comments_BV1_reply_20260101_000000.json'),
                  encoding='utf-8') as f:
            data = json.load(f)
        # rcount 倒序
        self.assertEqual([c['rpid'] for c in data['comments']], [2, 1])


class TestOutputMode3Truncation(unittest.TestCase):
    """模式 3 的截断状态写入 JSON。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.root = {'rpid': 111, 'root': 0, 'parent': 0, 'uname': 'A',
                     'uid': '1', 'level': 1, 'message': 'm', 'pic_urls': [],
                     'like': 0, 'ctime': 1,
                     'pictures': [], 'rcount': 0, 'is_top': False}

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, truncated, ts):
        with mock.patch.object(m, '_now_ts_tag', return_value=ts), \
                redirect_stdout(io.StringIO()):
            m.output_mode3(dict(self.root), [], {}, {'title': 'T'}, 'BV1',
                           111, 'flat', self.dir, truncated)
        path = os.path.join(self.dir, f'replies_BV1_root111_flat_{ts}.json')
        with open(path, encoding='utf-8') as f:
            return json.load(f)

    def test_truncated_floor_recorded(self):
        data = self._run(True, '20260101_000020')
        self.assertEqual(data['truncation'],
                         {'root': False, 'subreply_rpids': [111]})
        self.assertEqual(data['schema'], m.SCHEMA_VERSION)

    def test_complete_floor_has_empty_list(self):
        data = self._run(False, '20260101_000021')
        self.assertEqual(data['truncation'],
                         {'root': False, 'subreply_rpids': []})


class TestUnionMerge(unittest.TestCase):
    """并集合并：按 rpid 去重，is_top 取或。"""

    def test_merge_dedupes_and_keeps_top(self):
        primary = [{'rpid': 1, 'is_top': False}, {'rpid': 2, 'is_top': False}]
        secondary = [{'rpid': 1, 'is_top': True}, {'rpid': 3, 'is_top': False}]
        merged, overlap = m.merge_root_comments(primary, secondary)
        self.assertEqual([c['rpid'] for c in merged], [1, 2, 3])
        self.assertEqual(overlap, 1)
        self.assertTrue(merged[0]['is_top'])


class TestUnionFetch(unittest.TestCase):
    """fetch_roots_with_union：仅在主池撞上限且为时间排序时补热度池。"""

    def _call(self, side_effect, union_ckpt='ckpt_hot.json'):
        with mock.patch.object(m, 'fetch_root_comments', side_effect=side_effect), \
                redirect_stdout(io.StringIO()):
            return m.fetch_roots_with_union(None, 1, 0, 1, 'ckpt_time.json', union_ckpt)

    def test_skips_when_not_truncated(self):
        roots, _, partial, truncated, info = self._call(
            [([{'rpid': 1, 'is_top': False}], 10, False, False)])
        self.assertFalse(info['applied'])
        self.assertEqual(info['skipped'], 'primary_not_truncated')
        self.assertEqual(len(roots), 1)

    def test_skips_on_primary_partial(self):
        _, _, partial, _, info = self._call(
            [([{'rpid': 1, 'is_top': False}], 6000, True, True)])
        self.assertTrue(partial)
        self.assertEqual(info['skipped'], 'primary_partial')
        self.assertFalse(info['applied'])

    def test_merges_hot_pool_when_truncated(self):
        time_roots = [{'rpid': i, 'is_top': False} for i in range(1, 5011)]
        hot_roots = [{'rpid': i, 'is_top': False} for i in range(4800, 7001)]
        roots, hint, partial, truncated, info = self._call(
            [(time_roots, 7000, False, True), (hot_roots, 7000, False, True)])
        self.assertTrue(info['applied'])
        self.assertEqual(len(roots), 7000)
        self.assertEqual(info['overlap'], 211)
        self.assertEqual(info['merged'], 7000)
        self.assertEqual(len(info['pools']), 2)
        self.assertEqual(hint, 7000)

    def test_hot_partial_marks_info_and_warns(self):
        time_roots = [{'rpid': 1, 'is_top': False}]
        hot_roots = [{'rpid': 2, 'is_top': False}]
        out = io.StringIO()
        with mock.patch.object(
                m, 'fetch_root_comments',
                side_effect=[(time_roots, 10, False, True),
                             (hot_roots, 10, True, False)]), \
                redirect_stdout(out):
            roots, _, partial, _, info = m.fetch_roots_with_union(
                None, 1, 0, 1, 'ckpt_time.json', 'ckpt_hot.json')
        self.assertFalse(partial)
        self.assertTrue(info['applied'])
        self.assertTrue(info['hot_partial'])
        self.assertEqual(len(roots), 2)
        self.assertIn('热度补池未拉完', out.getvalue())


class TestSubReplyTruncation(unittest.TestCase):
    """单层楼中楼撞 2000 条上限时返回 truncated=True。"""

    def test_truncated_after_max_pages(self):
        def fake_request(session, url, params, **kwargs):
            base = (params['pn'] - 1) * 20
            return {'code': 0, 'data': {'replies': [
                {'rpid': base + i, 'root': 1, 'parent': 1,
                 'member': {'uname': 'u', 'mid': 9,
                            'level_info': {'current_level': 1}},
                 'content': {'message': 'x'}, 'like': 0, 'ctime': 1}
                for i in range(20)]}}

        with mock.patch.object(m, 'request_wbi', side_effect=fake_request), \
                mock.patch.object(m.time, 'sleep'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_for_root(None, 1, 1)

        self.assertEqual(len(replies), m.MAX_SUB_PAGES * 20)
        self.assertFalse(partial)
        self.assertTrue(truncated)

    def test_last_page_short_is_not_truncated(self):
        """末页不满 20 条时已确定没有更多，不应标记截断（D1）。"""

        def fake_request(session, url, params, **kwargs):
            pn = params['pn']
            n = 3 if pn == m.MAX_SUB_PAGES else 20
            base = (pn - 1) * 20
            return {'code': 0, 'data': {'replies': [
                {'rpid': base + i, 'root': 1, 'parent': 1,
                 'member': {'uname': 'u', 'mid': 9,
                            'level_info': {'current_level': 1}},
                 'content': {'message': 'x'}, 'like': 0, 'ctime': 1}
                for i in range(n)]}}

        with mock.patch.object(m, 'request_wbi', side_effect=fake_request), \
                mock.patch.object(m.time, 'sleep'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_for_root(None, 1, 1)

        self.assertEqual(len(replies), (m.MAX_SUB_PAGES - 1) * 20 + 3)
        self.assertFalse(partial)
        self.assertFalse(truncated)

    def test_partial_on_request_failure_keeps_collected(self):
        """满页之后请求失败：partial=True、truncated=False，已取数据不丢。"""
        page = {'code': 0, 'data': {'replies': [
            {'rpid': i, 'root': 1, 'parent': 1,
             'member': {'uname': 'u', 'mid': 9,
                        'level_info': {'current_level': 1}},
             'content': {'message': 'x'}, 'like': 0, 'ctime': 1}
            for i in range(20)]}}
        with mock.patch.object(m, 'request_wbi',
                               side_effect=[page, None]), \
                mock.patch.object(m.time, 'sleep'), \
                redirect_stdout(io.StringIO()):
            got, partial, truncated = m.fetch_replies_for_root(None, 1, 1)
        self.assertEqual(len(got), 20)
        self.assertTrue(partial)
        self.assertFalse(truncated)

    def test_short_page_stops_without_probing_empty_page(self):
        """25 条回复：第 2 页 5 条即结束，不应再请求第 3 页。"""
        pns = []

        def fake_request(session, url, params, **kwargs):
            pn = params['pn']
            pns.append(pn)
            n = 20 if pn == 1 else 5
            base = (pn - 1) * 20
            return {'code': 0, 'data': {
                'page': {'count': 25, 'num': pn, 'size': 20},
                'replies': [
                    {'rpid': base + i, 'root': 1, 'parent': 1,
                     'member': {'uname': 'u', 'mid': 9,
                                'level_info': {'current_level': 1}},
                     'content': {'message': 'x'}, 'like': 0, 'ctime': 1}
                    for i in range(n)]}}

        with mock.patch.object(m, 'request_wbi', side_effect=fake_request), \
                mock.patch.object(m.time, 'sleep'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_for_root(None, 1, 1)

        self.assertEqual(len(replies), 25)
        self.assertEqual(pns, [1, 2])          # 不再探测第 3 页
        self.assertFalse(partial)
        self.assertFalse(truncated)

    def test_cross_page_duplicate_rpids_deduped(self):
        """相邻页出现重复 rpid（翻页期间新回复插入）时只保留首次。"""
        def fake_request(session, url, params, **kwargs):
            pn = params['pn']
            ids = range(1, 21) if pn == 1 else [19, 20, 21, 22, 23]
            return {'code': 0, 'data': {'replies': [
                {'rpid': i, 'root': 1, 'parent': 1,
                 'member': {'uname': 'u', 'mid': 9,
                            'level_info': {'current_level': 1}},
                 'content': {'message': 'x'}, 'like': 0, 'ctime': 1}
                for i in ids]}}

        with mock.patch.object(m, 'request_wbi', side_effect=fake_request), \
                mock.patch.object(m.time, 'sleep'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_for_root(None, 1, 1)

        self.assertEqual([r['rpid'] for r in replies], list(range(1, 24)))
        self.assertFalse(partial)
        self.assertFalse(truncated)

    def test_empty_first_page_is_not_truncated(self):
        """首页为空：正常结束，不误报 partial/truncated。"""
        with mock.patch.object(m, 'request_wbi',
                               return_value={'code': 0, 'data': {'replies': []}}), \
                mock.patch.object(m.time, 'sleep'), \
                redirect_stdout(io.StringIO()):
            got, partial, truncated = m.fetch_replies_for_root(None, 1, 1)
        self.assertEqual(got, [])
        self.assertFalse(partial)
        self.assertFalse(truncated)


class _FakeTqdm:
    def __init__(self, iterable):
        self._iterable = iterable

    def __iter__(self):
        return iter(self._iterable)

    def set_description(self, *args, **kwargs):
        pass

    def close(self):
        pass


class TestSubReplyRetry(unittest.TestCase):
    """fetch_replies_with_retry：交互式重试的分支。"""

    def test_retry_yes_replaces_and_clears_partial(self):
        first = [{'rpid': 1, 'root': 1}]
        second = [{'rpid': 1, 'root': 1}, {'rpid': 2, 'root': 1}]
        with mock.patch.object(m, 'fetch_replies_for_root',
                               side_effect=[(first, True, False), (second, False, False)]) as fetch, \
                mock.patch.object(m, 'timed_input', return_value='y'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_with_retry(None, 1, 1)
        self.assertEqual([r['rpid'] for r in replies], [1, 2])   # 整体替换，不叠加
        self.assertFalse(partial)
        self.assertFalse(truncated)
        self.assertEqual(fetch.call_count, 2)

    def test_retry_no_keeps_partial(self):
        first = [{'rpid': 1, 'root': 1}]
        with mock.patch.object(m, 'fetch_replies_for_root',
                               return_value=(first, True, False)) as fetch, \
                mock.patch.object(m, 'timed_input', return_value='n'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_with_retry(None, 1, 1)
        self.assertEqual(replies, first)
        self.assertTrue(partial)
        self.assertFalse(truncated)
        self.assertEqual(fetch.call_count, 1)

    def test_eof_keeps_partial_without_crash(self):
        first = [{'rpid': 1, 'root': 1}]
        with mock.patch.object(m, 'fetch_replies_for_root',
                               return_value=(first, True, False)), \
                mock.patch.object(m, 'timed_input', side_effect=EOFError), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_with_retry(None, 1, 1)
        self.assertEqual(replies, first)
        self.assertTrue(partial)
        self.assertFalse(truncated)

    def test_retry_truncated_is_not_swallowed(self):
        first = [{'rpid': 1, 'root': 1}]
        with mock.patch.object(m, 'fetch_replies_for_root',
                               side_effect=[(first, True, False), (first, False, True)]) as fetch, \
                mock.patch.object(m, 'timed_input', return_value='y'), \
                redirect_stdout(io.StringIO()):
            replies, partial, truncated = m.fetch_replies_with_retry(None, 1, 1)
        self.assertFalse(partial)
        self.assertTrue(truncated)          # 重试后的截断状态不能被吞掉
        self.assertEqual(fetch.call_count, 2)


class TestFetchAllReplies(unittest.TestCase):
    """fetch_all_replies：失败/截断楼层的聚合。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cp = os.path.join(self._tmp.name, 'checkpoint.json')
        self.roots = [
            {'rpid': 111, 'root': 0, 'uname': 'A', 'uid': '1', 'level': 1,
             'message': 'm', 'ctime': 1, 'like': 0, 'parent': 0,
             'pic_urls': [], 'rcount': 2, 'is_top': False},
            {'rpid': 222, 'root': 0, 'uname': 'B', 'uid': '2', 'level': 1,
             'message': 'm', 'ctime': 1, 'like': 0, 'parent': 0,
             'pic_urls': [], 'rcount': 1, 'is_top': False},
            {'rpid': 333, 'root': 0, 'uname': 'C', 'uid': '3', 'level': 1,
             'message': 'm', 'ctime': 1, 'like': 0, 'parent': 0,
             'pic_urls': [], 'rcount': 1, 'is_top': False},
        ]

    def tearDown(self):
        self._tmp.cleanup()

    def test_partial_floor_refetched_and_replaced_on_resume(self):
        roots = [{'rpid': 111, 'root': 0, 'uname': 'A', 'rcount': 2}]
        bar = lambda it=None, **kw: _FakeTqdm(it)
        old = {'rpid': 1, 'root': 111}
        new = [{'rpid': 2, 'root': 111}, {'rpid': 3, 'root': 111}]

        def run(fetch):
            with mock.patch.object(m, 'fetch_replies_for_root', fetch), \
                    mock.patch.object(m, 'tqdm', side_effect=bar), \
                    redirect_stdout(io.StringIO()):
                return m.fetch_all_replies(None, 1, roots, self.cp)

        data, failed, truncated = run(mock.Mock(return_value=([old], True, False)))
        self.assertEqual(failed, [111])

        fetch2 = mock.Mock(return_value=(new, False, False))
        data, failed, truncated = run(fetch2)
        self.assertTrue(fetch2.called)        # partial 楼层必须重取
        rpids = [c['rpid'] for c in data]
        self.assertNotIn(1, rpids)            # 旧数据被替换
        self.assertIn(2, rpids)
        self.assertIn(3, rpids)
        self.assertEqual(failed, [])

        fetch3 = mock.Mock()
        run(fetch3)
        fetch3.assert_not_called()            # 重取成功后下次不再请求

    def test_failed_and_truncated_aggregation(self):
        def fake_fetch(session, aid, rpid):
            if rpid == 111:
                return ([{'rpid': 1, 'root': 111}], False, False)
            if rpid == 222:
                return ([{'rpid': 2, 'root': 222}], True, False)
            return ([{'rpid': 3, 'root': 333}], False, True)

        with mock.patch.object(m, 'fetch_replies_for_root', side_effect=fake_fetch), \
                mock.patch.object(m, 'tqdm',
                                  side_effect=lambda it=None, **kw: _FakeTqdm(it)), \
                redirect_stdout(io.StringIO()):
            all_data, failed, truncated = m.fetch_all_replies(None, 1, self.roots, self.cp)

        self.assertEqual(failed, [222])
        self.assertEqual(truncated, [333])
        rpids = [c['rpid'] for c in all_data]
        self.assertEqual(len(rpids), 6)                 # 3 一级 + 3 楼中楼
        self.assertEqual(rpids[3:], [1, 2, 3])


class TestSubReplyResume(unittest.TestCase):
    """楼中楼续传后仍应报告此前的截断状态（D2）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cp = os.path.join(self._tmp.name, 'checkpoint.json')
        self.roots = [
            {'rpid': 111, 'root': 0, 'uname': 'A', 'uid': '1', 'level': 1,
             'message': 'm', 'ctime': 1, 'like': 0, 'parent': 0,
             'pic_urls': [], 'rcount': 3, 'is_top': False},
        ]
        self.replies = [{'rpid': 9001, 'root': 111, 'uname': 'u', 'uid': '9',
                         'level': 1, 'message': 'r', 'ctime': 2, 'like': 0,
                         'parent': 111, 'pic_urls': [], 'is_top': False}]
        self.tqdm_patch = mock.patch.object(
            m, 'tqdm', side_effect=lambda it=None, **kw: _FakeTqdm(it))

    def tearDown(self):
        self._tmp.cleanup()

    def test_truncation_survives_resume(self):
        with self.tqdm_patch, \
                mock.patch.object(m, 'fetch_replies_for_root',
                                  return_value=(list(self.replies), False, True)), \
                redirect_stdout(io.StringIO()):
            m.fetch_all_replies(None, 1, self.roots, self.cp)   # 第一轮：该楼层撞上限

        with mock.patch.object(m, 'fetch_replies_for_root') as fetch, \
                mock.patch.object(m, 'tqdm',
                                  side_effect=lambda it=None, **kw: _FakeTqdm(it)), \
                redirect_stdout(io.StringIO()):
            all_data, failed, truncated = m.fetch_all_replies(None, 1, self.roots, self.cp)

        fetch.assert_not_called()          # 续传不应重复请求
        self.assertEqual(failed, [])
        self.assertEqual(truncated, [111])  # 当前为 [] → 红灯


class TestRetryFailedFloors(unittest.TestCase):
    """失败楼层重试：替换旧数据、截断追加、拒绝/中断时保持原状。"""

    def setUp(self):
        self.roots = [{'rpid': 111, 'uname': 'A'}, {'rpid': 222, 'uname': 'B'}]
        self.comments = [
            {'rpid': 111, 'root': 0, 'uname': 'A'},
            {'rpid': 9001, 'root': 111, 'message': 'old'},
            {'rpid': 9002, 'root': 222, 'message': 'other'},
        ]

    def _call(self, failed, truncated=None, ask=None):
        with mock.patch.object(m, 'fetch_replies_for_root') as fetch, \
                redirect_stdout(io.StringIO()):
            fetch.side_effect = self.fetch_side_effect
            result = m.retry_failed_subreplies(
                None, 1, failed, list(self.comments), list(truncated or []),
                self.roots, ask=ask)
        return result, fetch

    def test_success_replaces_replies_and_adds_truncated(self):
        self.fetch_side_effect = [
            ([{'rpid': 9101, 'root': 111}, {'rpid': 9102, 'root': 111}], False, True)]
        (all_comments, failed, truncated), fetch = self._call([111], ask=lambda p: 'y')
        rpids = [c['rpid'] for c in all_comments]
        self.assertNotIn(9001, rpids)                 # 旧数据被替换
        self.assertIn(9101, rpids)
        self.assertIn(9002, rpids)                    # 其他楼层不受影响
        self.assertEqual(failed, [])
        self.assertEqual(truncated, [111])            # 重试撞上限要记录
        self.assertEqual(fetch.call_count, 1)

    def test_decline_keeps_state(self):
        self.fetch_side_effect = []
        (all_comments, failed, truncated), fetch = self._call([111], ask=lambda p: 'n')
        self.assertEqual(all_comments, self.comments)
        self.assertEqual(failed, [111])
        self.assertEqual(truncated, [])
        fetch.assert_not_called()

    def test_partial_again_stays_failed_then_decline(self):
        self.fetch_side_effect = [([{'rpid': 9101, 'root': 111}], True, False)]
        answers = iter(['y', 'n'])
        (all_comments, failed, truncated), fetch = self._call(
            [111], ask=lambda p: next(answers))
        self.assertEqual(failed, [111])               # 再次失败仍留在待重试列表
        self.assertEqual(fetch.call_count, 1)
        self.assertIn(9101, [c['rpid'] for c in all_comments])

    def test_eof_stops_without_crash(self):
        self.fetch_side_effect = []

        def ask(prompt):
            raise EOFError
        (all_comments, failed, truncated), fetch = self._call([111], ask=ask)
        self.assertEqual(all_comments, self.comments)
        self.assertEqual(failed, [111])
        fetch.assert_not_called()

    def test_success_writes_complete_journal(self):
        self.fetch_side_effect = [([{'rpid': 9101, 'root': 111}], False, False)]
        with tempfile.TemporaryDirectory() as d:
            cp = os.path.join(d, 'checkpoint.json')
            with mock.patch.object(m, 'fetch_replies_for_root') as fetch, \
                    redirect_stdout(io.StringIO()):
                fetch.side_effect = self.fetch_side_effect
                m.retry_failed_subreplies(
                    None, 1, [111], list(self.comments), [], self.roots,
                    checkpoint_file=cp, ask=lambda p: 'y')
            done, replies, truncated, partial = m._load_reply_journal(cp)
        self.assertEqual(done, {111})
        self.assertEqual(partial, set())
        self.assertEqual(truncated, set())

    def test_truncated_not_duplicated(self):
        self.fetch_side_effect = [([{'rpid': 9101, 'root': 111}], False, True)]
        (_, _, truncated), _ = self._call([111], truncated=[111], ask=lambda p: 'y')
        self.assertEqual(truncated, [111])


class TestFinalizeFlow(unittest.TestCase):
    """主流程收尾：截断备注、输出后清理检查点。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        # 真实流程中 save_view_info_md 会先生成 view.md，备注只做追加
        with io.open(os.path.join(self.dir, m.VIEW_MD_NAME), 'w', encoding='utf-8') as f:
            f.write('# 测试视频\n')

    def tearDown(self):
        self._tmp.cleanup()

    def _view(self):
        path = os.path.join(self.dir, m.VIEW_MD_NAME)
        return io.open(path, encoding='utf-8').read()

    def test_record_truncation_notes_lists_rpids(self):
        m.record_truncation_notes(self.dir, [111, 222])
        text = self._view()
        self.assertIn('111', text)
        self.assertIn('222', text)
        self.assertIn(str(m.MAX_SUB_PAGES * 20), text)

    def test_record_truncation_notes_noop_when_empty(self):
        before = self._view()
        m.record_truncation_notes(self.dir, [])
        self.assertEqual(self._view(), before)

    def test_record_union_notes_warns_hot_partial(self):
        info = {'applied': True, 'overlap': 100, 'merged': 7920,
                'hot_partial': True,
                'pools': [{'sort': 'time', 'fetched': 5020, 'truncated': True},
                          {'sort': 'hot', 'fetched': 3000, 'truncated': False}]}
        m.record_union_notes(self.dir, info)
        text = self._view()
        self.assertIn('并集补池', text)
        self.assertIn('热度池未拉完', text)
        self.assertIn('3000', text)

    def test_record_union_notes_complete_has_no_warning(self):
        info = {'applied': True, 'overlap': 100, 'merged': 7920,
                'hot_partial': False,
                'pools': [{'sort': 'time', 'fetched': 5020, 'truncated': True},
                          {'sort': 'hot', 'fetched': 3000, 'truncated': True}]}
        m.record_union_notes(self.dir, info)
        text = self._view()
        self.assertIn('并集补池', text)
        self.assertNotIn('热度池未拉完', text)

    def test_record_union_notes_noop_when_not_applied(self):
        before = self._view()
        m.record_union_notes(self.dir, {'applied': False, 'pools': [], 'merged': 0})
        m.record_union_notes(self.dir, None)
        self.assertEqual(self._view(), before)

    def test_finalize_mode1_outputs_then_removes_checkpoints(self):
        events = []
        with mock.patch.object(m, 'output_mode1_mode2',
                               side_effect=lambda *a, **k: events.append('output')), \
                mock.patch.object(m, 'remove_checkpoint',
                                  side_effect=lambda p: events.append(('rm', p))):
            m.finalize_mode1([], {'title': 'T'}, 'BV1', '按时间', self.dir,
                             'time', None, None, ['a', 'b'])
        self.assertEqual(events, ['output', ('rm', 'a'), ('rm', 'b')])

    def test_finalize_mode1_keeps_checkpoints_when_output_fails(self):
        with mock.patch.object(m, 'output_mode1_mode2',
                               side_effect=OSError('disk full')), \
                mock.patch.object(m, 'remove_checkpoint') as remove:
            with self.assertRaises(OSError):
                m.finalize_mode1([], {'title': 'T'}, 'BV1', '按时间', self.dir,
                                 'time', None, None, ['a'])
        remove.assert_not_called()

    def test_finalize_mode3_writes_note_when_truncated(self):
        with mock.patch.object(m, 'output_mode3'), \
                redirect_stdout(io.StringIO()):
            m.finalize_mode3({'rpid': 1}, [], {}, {'title': 'T'}, 'BV1',
                             111, 1, self.dir, True)
        self.assertIn('111', self._view())

    def test_finalize_mode3_no_note_when_not_truncated(self):
        before = self._view()
        with mock.patch.object(m, 'output_mode3'), \
                redirect_stdout(io.StringIO()):
            m.finalize_mode3({'rpid': 1}, [], {}, {'title': 'T'}, 'BV1',
                             111, 1, self.dir, False)
        self.assertEqual(self._view(), before)


class TestCliArgs(unittest.TestCase):
    """命令行参数：--sort-by 的默认值与取值。"""

    def test_sort_by_default_and_value(self):
        self.assertIsNone(m.parse_args([]).sort_by)
        self.assertEqual(m.parse_args(['--sort-by', 'hot']).sort_by, 'hot')
        self.assertEqual(m.parse_args(['--sort-by', 'reply']).sort_by, 'reply')

    def test_version_flag(self):
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            m.parse_args(['--version'])
        self.assertEqual(cm.exception.code, 0)
        out = buf.getvalue()
        self.assertIn(m.__version__, out)
        self.assertIn(f'schema {m.SCHEMA_VERSION}', out)


class TestCookieFile(unittest.TestCase):
    """Cookie 文件读取与清洗。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, 'bilicookie.txt')

    def tearDown(self):
        self._tmp.cleanup()

    def test_strips_prefix_bom_and_quotes(self):
        with open(self.path, 'w', encoding='utf-8-sig') as f:
            f.write('  Cookie: "SESSDATA=abc"  \n')
        self.assertEqual(m.load_cookie_from_file(self.path), 'SESSDATA=abc')

    def test_missing_and_empty_return_none(self):
        self.assertIsNone(m.load_cookie_from_file(self.path))
        open(self.path, 'w').close()
        self.assertIsNone(m.load_cookie_from_file(self.path))


class TestShortLink(unittest.TestCase):
    """b23.tv 分支：mock 掉网络。"""

    def test_resolved_link_yields_bvid(self):
        with mock.patch.object(
                m, '_resolve_short_link',
                return_value='https://www.bilibili.com/video/BV1xx411c7mD'), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(m.extract_bvid('https://b23.tv/abc'),
                             'BV1xx411c7mD')


class TestMiscParsers(unittest.TestCase):
    """其他纯函数边界。"""

    def test_rpid_prefers_comment_root_id(self):
        raw = ('https://www.bilibili.com/video/BV1?comment_root_id=111'
               '&x=1#reply222')
        self.assertEqual(m.extract_root_rpid(raw), 111)

    def test_ts_to_str_zero_and_format(self):
        self.assertEqual(m.ts_to_str(0), '未知时间')
        self.assertRegex(m.ts_to_str(1700000000),
                         r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')

    def test_md_escape_cell(self):
        self.assertEqual(m._md_escape_cell('a|b\nc'), 'a\\|b<br>c')


class TestTopItems(unittest.TestCase):
    """置顶评论提取：两种形态 + 去重。"""

    def test_extracts_and_dedupes(self):
        data = {'data': {
            'top_replies': [{'rpid': 1}, {'rpid': 1}],
            'top': {'admin': {'rpid': 2}, 'upper': {'rpid': 3}},
        }}
        self.assertEqual([x['rpid'] for x in m._extract_top_items(data)],
                         [1, 2, 3])

    def test_empty_payload(self):
        self.assertEqual(m._extract_top_items({}), [])
        self.assertEqual(m._extract_top_items({'data': None}), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
