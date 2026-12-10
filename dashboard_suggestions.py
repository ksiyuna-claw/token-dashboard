"""Read an optional Markdown suggestion box and its monthly archives."""

import os
from pathlib import Path
import re

from dashboard_quota import load_project_config


def resolve_suggestion_box_dir(project_dir=None):
    env_dir = os.environ.get('DASHBOARD_SUGGESTION_BOX_DIR', '').strip()
    if env_dir:
        return Path(os.path.expanduser(env_dir))
    cfg = load_project_config(project_dir or os.path.dirname(os.path.abspath(__file__)))
    cfg_dir = str(cfg.get('suggestion_box_dir') or '').strip() if isinstance(cfg, dict) else ''
    if cfg_dir:
        return Path(os.path.expanduser(cfg_dir))
    return Path(project_dir or Path(__file__).resolve().parent) / 'suggestion_box'


DEFAULT_PENDING_RULES_PATH = resolve_suggestion_box_dir() / '待审规则建议.md'


def _read_rule_rows(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise OSError('Expected a suggestion box file')
    rows = []
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line.startswith('|'):
            continue
        cells = re.split(r'(?<!\\)\|', line[1:])
        if cells[-1] == '':
            cells.pop()
        if len(cells) != 5:
            continue
        date, source, target, proposal, result = (cell.strip().replace(r'\|', '|') for cell in cells)
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not proposal or not result:
            continue
        rows.append({
            'date': date, 'source': source, 'target': target,
            'proposal': proposal, 'result': result,
        })
    return rows


def read_pending_rules(path=None):
    target = Path(path) if path else (resolve_suggestion_box_dir() / '待审规则建议.md')
    if not target.is_file():
        return []
    return [row for row in reversed(_read_rule_rows(target)) if row['result'] == '待审']


def read_suggestion_box(root=None):
    root_path = Path(root) if root else resolve_suggestion_box_dir()
    if not root_path.is_dir():
        return {'pending': [], 'archives': [], 'configured': False}
    try:
        pending = read_pending_rules(root_path / '待审规则建议.md')
    except (OSError, UnicodeError):
        pending = []

    archives_dir = root_path / '已审归档'
    archives = []
    if archives_dir.is_dir() and not archives_dir.is_symlink():
        try:
            for path in sorted(archives_dir.iterdir(), reverse=True):
                if re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])\.md', path.name):
                    rows = _read_rule_rows(path)
                    if rows:
                        archives.append({'month': path.stem, 'entries': rows})
        except (OSError, UnicodeError):
            archives = []

    return {'pending': pending, 'archives': archives, 'configured': True}
