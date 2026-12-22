import json
import os
import re
import sys
from pathlib import Path
SPELLS_FILE = Path('spells.json')
SPELLS_DIR = Path('spells-data')
MANIFEST_FILE = Path('spells-manifest.json')


def fail(message):
    print(f'Ошибка: {message}', file=sys.stderr)
    sys.exit(1)


def sync_split_files(spells):
    for path in SPELLS_DIR.glob('*.json'):
        path.unlink()
    files = []
    for spell in spells:
        path = SPELLS_DIR / f"{spell['level']}-{re.sub(r'[^\w]+', '-', spell['nameRu'].lower(), flags=re.UNICODE).strip('-')}.json"
        path.write_text(json.dumps(spell, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        files.append(path.as_posix())
    MANIFEST_FILE.write_text(json.dumps(sorted(files), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def get_block(body, heading):
    """Достаёт значение из блока «### Заголовок»."""
    body = body.replace('\r\n', '\n')
    pattern = rf'^### {re.escape(heading)}\s*\n(.+?)\s*(?:\n\s*\n|\n### |\Z)'
    match = re.search(pattern, body, re.M | re.S)
    return match.group(1).strip() if match else ''


def main():
    body = os.environ.get('ISSUE_BODY', '')
    name = get_block(body, 'Заклинание для удаления')
    spell_id = get_block(body, 'ID')
    if spell_id == '-':
        spell_id = ''

    if not name and not spell_id:
        fail('в обращении не найдено заклинание для удаления.')

    spells = json.loads(SPELLS_FILE.read_text(encoding='utf-8'))

    if spell_id:
        kept = [s for s in spells if s.get('id') != spell_id]
    else:
        kept = [s for s in spells if s['nameRu'].strip().lower() != name.lower()]

    if len(kept) == len(spells):
        fail(f'заклинание «{name or spell_id}» не найдено в spells.json.')

    SPELLS_FILE.write_text(
        json.dumps(kept, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )
    sync_split_files(kept)
    print(f'Удалено заклинание: {name or spell_id}')


if __name__ == '__main__':
    main()
