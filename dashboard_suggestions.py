"""Read the shared suggestion box and its monthly Markdown archives."""

from pathlib import Path
import re


SUGGESTION_BOX = Path(__file__).resolve().parent.parent / '虾厂意见箱'
DEFAULT_PENDING_RULES_PATH = SUGGESTION_BOX / '待审规则建议.md'


def _read_rule_rows(path):
    path = Path(path)
    if path.is_symlink() or 'workspace-xiaohexia' in str(path.resolve()) or not path.is_file():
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


def read_pending_rules(path=DEFAULT_PENDING_RULES_PATH):
    return [row for row in reversed(_read_rule_rows(path)) if row['result'] == '待审']


def read_suggestion_box(root=SUGGESTION_BOX):
    try:
        pending = read_pending_rules(root / '待审规则建议.md')
    except (OSError, UnicodeError):
        pending = None

    archives_dir = root / '已审归档'
    try:
        if archives_dir.is_symlink() or 'workspace-xiaohexia' in str(archives_dir.resolve()):
            raise OSError('Expected the suggestion box archive directory')
        archives = []
        for path in sorted(archives_dir.iterdir(), reverse=True):
            if re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])\.md', path.name):
                rows = _read_rule_rows(path)
                if rows:
                    archives.append({'month': path.stem, 'entries': rows})
    except (OSError, UnicodeError):
        archives = None

    return {'pending': pending, 'archives': archives}
