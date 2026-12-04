import sqlite3
import tempfile
import unittest
from pathlib import Path

import token_dashboard_server as server


class T3ScheduledTasksTests(unittest.TestCase):
    def test_schedule_to_human_variants(self):
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"fixed_time","timeOfDay":"09:00"}'),
            '每天 09:00',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"fixed_time","timeOfDay":"08:30","weekdays":[1,2,3,4,5]}'),
            '工作日 08:30',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"fixed_time","timeOfDay":"10:00","weekdays":[0,6]}'),
            '周末 10:00',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"fixed_time","timeOfDay":"21:00","weekdays":[1,4]}'),
            '每周一/四 21:00',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"interval","everyMs":900000}'),
            '每15分钟',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"interval","everyMs":7200000}'),
            '每2小时',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"once","runAt":"2026-12-05T01:00:00.000Z"}'),
            '单次 2026-12-05 09:00',
        )
        self.assertEqual(
            server._t3_schedule_to_human('{"type":"webhook"}'),
            'Webhook 触发',
        )

    def test_missing_db_or_missing_table_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'nope.sqlite'
            self.assertEqual(server._read_t3_scheduled_tasks(missing), [])

            empty_db = Path(tmp) / 'empty.sqlite'
            conn = sqlite3.connect(empty_db)
            conn.execute('CREATE TABLE other_table (id TEXT)')
            conn.commit()
            conn.close()
            self.assertEqual(server._read_t3_scheduled_tasks(empty_db), [])

    def test_reads_scheduled_tasks_and_joins_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / 'statev2.sqlite'
            conn = sqlite3.connect(db_path)
            conn.execute(
                'CREATE TABLE projection_projects (project_id TEXT PRIMARY KEY, title TEXT)'
            )
            conn.execute(
                '''
                CREATE TABLE scheduled_tasks (
                    task_id TEXT PRIMARY KEY,
                    title TEXT,
                    enabled INTEGER,
                    schedule_json TEXT,
                    project_id TEXT,
                    model_selection_json TEXT,
                    next_run_at TEXT,
                    last_run_at TEXT,
                    last_run_status TEXT,
                    last_run_error TEXT,
                    run_count INTEGER
                )
                '''
            )
            conn.execute("INSERT INTO projection_projects VALUES ('p1', 'T3办公室')")
            conn.execute(
                '''
                INSERT INTO scheduled_tasks VALUES (
                    't-active', '每日一文', 1,
                    '{"type":"fixed_time","timeOfDay":"09:00"}',
                    'p1',
                    '{"instanceId":"antigravity_2","model":"gemini-4-neon"}',
                    '2026-12-05T01:00:00.000Z',
                    '2026-12-04T01:00:03.000Z',
                    'succeeded', NULL, 3
                )
                '''
            )
            conn.execute(
                '''
                INSERT INTO scheduled_tasks VALUES (
                    't-disabled', '停用巡检', 0,
                    '{"type":"interval","everyMs":1800000}',
                    NULL, NULL, NULL, NULL, NULL, NULL, 0
                )
                '''
            )
            conn.execute(
                '''
                INSERT INTO scheduled_tasks VALUES (
                    't-failed', '异常任务', 1,
                    '{"type":"webhook"}',
                    'p-unknown',
                    '{"provider":"codex","model":"gpt-5.4"}',
                    '2026-12-04T02:00:00.000Z',
                    '2026-12-04T01:30:00.000Z',
                    'failed', 'timeout', 1
                )
                '''
            )
            conn.commit()
            conn.close()

            rows = server._read_t3_scheduled_tasks(db_path)
            self.assertEqual([r['id'] for r in rows], ['t-failed', 't-active', 't-disabled'])

            failed, active, disabled = rows
            self.assertEqual(failed['lastRunStatus'], 'error')
            self.assertEqual(failed['lastRunError'], 'timeout')
            self.assertEqual(failed['scheduleHuman'], 'Webhook 触发')
            self.assertEqual(failed['providerInstance'], 'codex')
            self.assertEqual(failed['model'], 'gpt-5.4')

            self.assertEqual(active['name'], '每日一文')
            self.assertEqual(active['project'], 'T3办公室')
            self.assertTrue(active['enabled'])
            self.assertEqual(active['scheduleHuman'], '每天 09:00')
            self.assertEqual(active['lastRunStatus'], 'ok')
            self.assertEqual(active['runCount'], 3)
            self.assertEqual(active['providerInstance'], 'antigravity_2')
            self.assertEqual(active['model'], 'gemini-4-neon')
            self.assertIsNotNone(active['lastRunAtMs'])
            self.assertIsNotNone(active['nextRunAtMs'])

            self.assertFalse(disabled['enabled'])
            self.assertEqual(disabled['project'], '全局')
            self.assertEqual(disabled['scheduleHuman'], '每30分钟')
            self.assertEqual(disabled['lastRunStatus'], 'unknown')


if __name__ == '__main__':
    unittest.main()
