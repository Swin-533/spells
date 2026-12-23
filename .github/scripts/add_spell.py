"""Добавляет заклинание из обращения (Issue) в spells.json.

Запускается из GitHub Action, когда вы ставите на обращение метку approved.
Текст обращения приходит через переменную окружения ISSUE_BODY.
"""
import json
import os
import re
import sys
import uuid
from pathlib import Path

SPELLS_FILE = Path('spells.json')
SPELLS_DIR = Path('spells-data')
MANIFEST_FILE = Path('spells-manifest.json')

SCHOOLS = {
    'Ограждение', 'Вызов', 'Прорицание', 'Очарование',
    'Воплощение', 'Иллюзия', 'Некромантия', 'Преобразование',
}

HEADINGS = {
    'Название на русском': 'ru',
    'Название на английском': 'en',
    'Круг': 'level',
    'Школа': 'school',
    'Источник': 'source',
    'Классы': 'classes',
    'Время накладывания': 'castingTime',
    'Дистанция': 'range',
    'Компоненты': 'components',
    'Длительность': 'duration',
    'Ритуал': 'ritual',
    'Альтернативное': 'alternative',
    'Хоумбрю': 'homebrew',
    'Описание': 'desc',
    'Оригинал на английском': 'original',
}


def fail(message):
    print(f'Ошибка: {message}', file=sys.stderr)
    sys.exit(1)


def parse_body(body):
    """Разбирает обращение вида «### Заголовок / значение»."""
    body = body.replace('\r\n', '\n')
    first = {}
    for match in re.finditer(r'^### (.+?)\s*$', body, re.M):
        key = HEADINGS.get(match.group(1).strip())
        if key and key not in first:
            first[key] = match

    ordered = sorted(first.items(), key=lambda item: item[1].start())
    result = {}
    for i, (key, match) in enumerate(ordered):
        end = ordered[i + 1][1].start() if i + 1 < len(ordered) else len(body)
        result[key] = body[match.end():end].strip()
    return result


def clean(value):
    """Знак «-» в форме означает «пусто»."""
    value = value.strip()
    return '' if value == '-' else value


def parse_level(value):
    value = value.strip().lower()
    if value in ('заговор', 'cantrip'):
        return 0
    match = re.match(r'\d+', value)
    if not match:
        fail(f'не удалось понять круг заклинания: «{value}».')
    level = int(match.group())
    if not 0 <= level <= 9:
        fail('круг заклинания должен быть от 0 до 9.')
    return level


def parse_bool(value):
    return value.strip().lower() in ('да', 'yes', 'true', '1', 'x')


def sort_key(spell):
    return (spell['level'], spell['nameRu'].lower().replace('ё', 'е'))


def slug(value):
    value = re.sub(r'[^\w]+', '-', value.lower(), flags=re.UNICODE).strip('-')
    return value or 'spell'


def sync_split_files(spells):
    SPELLS_DIR.mkdir(exist_ok=True)
    for path in SPELLS_DIR.glob('*.json'):
        path.unlink()
    files = []
    for spell in spells:
        path = SPELLS_DIR / f"{spell['level']}-{slug(spell['nameRu'])}.json"
        path.write_text(json.dumps(spell, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        files.append(path.as_posix())
    MANIFEST_FILE.write_text(json.dumps(sorted(files), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    data = parse_body(os.environ.get('ISSUE_BODY', ''))

    name_ru = data.get('ru', '').strip()
    description = data.get('desc', '').strip()
    if not name_ru or not description:
        fail('в обращении не найдены название или описание заклинания.')

    school = clean(data.get('school', ''))
    if school not in SCHOOLS:
        fail(f'неизвестная школа магии: «{school}».')

    spell = {
        'id': str(uuid.uuid4()),
        'nameRu': name_ru,
        'nameEn': clean(data.get('en', '')),
        'level': parse_level(data.get('level', '')),
        'school': school,
        'source': clean(data.get('source', '')) or 'Laserllama',
        'ritual': parse_bool(data.get('ritual', '')),
        'alternative': parse_bool(data.get('alternative', '')),
        'classes': [c.strip() for c in clean(data.get('classes', '')).split(',') if c.strip()],
        'castingTime': clean(data.get('castingTime', '')),
        'range': clean(data.get('range', '')),
        'components': clean(data.get('components', '')),
        'duration': clean(data.get('duration', '')),
        'descriptionMarkdown': description,
        'originalText': clean(data.get('original', '')),
    }

    homebrew = clean(data.get('homebrew', ''))
    if homebrew not in {'', 'modified', 'new'}:
        fail('неизвестный тип HB.')
    if homebrew:
        spell['homebrew'] = homebrew
    if homebrew == 'new':
        spell['source'] = 'Homebrew'
        spell['alternative'] = False
    if spell['source'] == 'Homebrew' and homebrew != 'new':
        fail('для источника Homebrew выберите совершенно новое заклинание HB.')

    if spell['source'] not in {'PHB 2014', 'TCE', 'XGE', 'Laserllama', 'Homebrew'}:
        fail(f'неизвестный источник: «{spell["source"]}»')

    if (len(name_ru) > 120 or len(spell['nameEn']) > 120 or len(description) > 20000
            or len(spell['originalText']) > 20000):
        fail('слишком длинное название или описание.')

    spells = json.loads(SPELLS_FILE.read_text(encoding='utf-8'))
    existing = next((s for s in spells if s['nameRu'].strip().lower() == name_ru.lower()), None)
    if existing is not None:
        if homebrew != 'modified':
            fail(f'заклинание «{name_ru}» уже есть в spells.json.')
        # Сохраняем идентификатор, источник, ALT и историю названий исходного заклинания.
        for field in ('id', 'source', 'alternative'):
            spell[field] = existing[field]
        if existing.get('homebrew') == 'new':
            spell['homebrew'] = 'new'
        existing.update(spell)
        for field in ('damage', 'saves', 'healing', 'tempHits'):
            existing.pop(field, None)
    else:
        spells.append(spell)
    spells.sort(key=sort_key)

    SPELLS_FILE.write_text(
        json.dumps(spells, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
    )
    sync_split_files(spells)
    print(f'Добавлено заклинание: {name_ru}')


if __name__ == '__main__':
    main()
