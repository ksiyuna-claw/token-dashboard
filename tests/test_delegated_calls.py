import unittest

from token_dashboard_server import _delegated_calls


def process(pid, parent, command):
    return pid, parent, 10, 4096, command


class DelegatedCalls(unittest.TestCase):
    gateway = process(5, 1, '/opt/homebrew/bin/node /opt/homebrew/lib/node_modules/openclaw/dist/index.js gateway --port 18789')
    shell = process(6, 5, '/bin/zsh -c bridge')

    def test_only_live_gateway_descendants_in_task_mode(self):
        desktop = process(9, 1, '/Applications/Codex.app/Contents/MacOS/Codex')
        rows = [self.gateway, self.shell, desktop,
                process(12, 9, '/opt/homebrew/bin/codex exec task'),
                process(13, 1, '/Users/me/.local/bin/agy --print task'),
                process(14, 6, '/bin/sh -c agy -p task'),
                process(15, 6, 'agy models'), process(16, 6, 'agy'),
                process(17, 6, 'codex app-server')]
        self.assertEqual(_delegated_calls(rows), {'codex': 'idle', 'agy': 'idle'})
        rows.append(process(20, 6, '/opt/homebrew/bin/codex exec --sandbox read-only resume session task'))
        self.assertEqual(_delegated_calls(rows), {'codex': 'working', 'agy': 'idle'})
        for flag in ('-p', '--print'):
            running = rows + [process(21, 6, f'/Users/me/.local/bin/agy {flag} task')]
            self.assertEqual(_delegated_calls(running), {'codex': 'working', 'agy': 'working'})
            self.assertEqual(_delegated_calls([r for r in running if r[0] != 20]), {'codex': 'idle', 'agy': 'working'})

    def test_missing_gateway_and_quoted_command(self):
        for rows in ([], [process(2, 1, 'sh -c node /path/openclaw/dist/index.js gateway --port 18789'),
                          process(3, 2, 'codex exec task')]):
            self.assertEqual(_delegated_calls(rows), {'codex': 'unknown', 'agy': 'unknown'})
