"""
ПРОВЕРКА СОГЛАСОВАННОСТИ ПРОЕКТА
Запуск: python tools/check_consistency.py
Код 0 при успехе, 1 при наличии проблем.
"""

import os
import re
import sys

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Запрещённые строки/паттерны
FORBIDDEN = [
    (r'1420\.405\s+[МГцMHz]', '1420.405 без 752/4058'),
    (r'15[×x]15', '15×15 рефлектор'),
    (r'1\.9\s*дБ', 'NF 1.9 дБ'),
    (r'0\.65\s*дБ/м', 'затухание 0.65 дБ/м'),
    (r'343\s*К', 'T_sys 343 К ( старое)'),
    (r'587\s*К', 'T_sys 587 К (старое)'),
    (r'[×x]2\.6', '×2.6 (устаревшее)'),
    (r'2\.885', '2.885 (устаревшее)'),
    (r'-169\.6', '-169.6 дБм (устаревшее)'),
    (r'mikHartley', 'mikHartley (непроверено)'),
    (r'radioastronomy\.ru', 'radioastronomy.ru (непроверено)'),
    (r'astrotower', 'astrotower (непроверено)'),
    (r'juno\.spaceweb', 'juno.spaceweb (непроверено)'),
    (r'mmm\.onlinems', 'mmm.onlinems (непроверено)'),
    (r'BPF-1420', 'BPF-1420 (непроверено)'),
    (r'JUPOS', 'JUPOS (непроверено)'),
    (r'утренний\s+объект', 'утренний объект'),
    (r'ИСПРАВЛЕНИЕ:', 'ИСПРАВЛЕНИЕ: в теле документа'),
    (r'\(исправлено\)', '(исправлено) в теле'),
    (r'ИСПРАВЛЕНИЯ В ЭТОЙ ВЕРСИИ', 'ИСПРАВЛЕНИЯ В ЭТОЙ ВЕРСИИ'),
    (r'allow_pickle\s*=\s*True', 'allow_pickle=True'),
    (r'Python\s+3\.8\+', 'Python 3.8+ (не проверено)'),
    (r'Стрел[^а-яё]', 'Стрелец без предупреждения'),
    (r'реальное\s+значение.*RG-58', 'реальное значение RG-58'),
]

# Ожидаемые константы (должны совпадать)
EXPECTED = {
    '5.28': 'сторона BiQuad',
    '42.2': 'проволока BiQuad',
    '20×20': 'рефлектор',
    '5.3': 'расстояние до рефлектора',
    '7.47': 'высота BiQuad',
    '14.9': 'ширина BiQuad',
    '344': 'T_sys без фильтра',
    '588': 'T_sys с SAW',
    '927': 'T_sys с кабелем',
    '0.63': 'ΔT без фильтра',
    '1.07': 'ΔT с SAW',
    '1.69': 'ΔT с кабелем',
    '0.85': 'затухание кабеля',
    '26.9': 'HPBW',
    '0.131': 'A_eff',
    '15.7': 'усиление',
    '1420.405752': 'частота HI',
    '1420105752': 'LO частота',
    '300000': 'LO offset',
    '300': 'интеграция по умолчанию',
    '33': 'smooth_bins по умолчанию',
    '6.0': 'detection_sigma',
}

# Файлы для проверки
EXTENSIONS = ('.txt', '.md', '.html', '.py', '.ino', '.svg')

def check_file(filepath):
    """Проверить файл на запрещённые паттерны."""
    issues = []
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
    except:
        return issues

    # Проверка запрещённых паттернов
    for pattern, desc in FORBIDDEN:
        if re.search(pattern, content, re.IGNORECASE):
            # Исключения для некоторых паттернов
            if pattern == 'Стрел[^а-яё]':
                # Проверить, есть ли предупреждение в той же строке/абзаце
                for line in content.split('\n'):
                    if 'Стрел' in line and ('недоступен' in line.lower() or 'предупрежд' in line.lower()):
                        break
                else:
                    issues.append(f"{desc} в {os.path.relpath(filepath)}")
            else:
                issues.append(f"{desc} в {os.path.relpath(filepath)}")

    return issues

def check_consistency():
    """Основная проверка."""
    all_issues = []

    for root, dirs, files in os.walk(PROJECT_DIR):
        # Пропускать служебные директории
        if any(x in root for x in ['__pycache__', '.git', 'recordings', 'skymaps']):
            continue

        for fname in files:
            if not fname.endswith(EXTENSIONS):
                continue
            fpath = os.path.join(root, fname)
            # Пропускать файлы с историей и сам скрипт
            rel = os.path.relpath(fpath, PROJECT_DIR).replace('\\', '/')
            if rel.startswith('CHANGELOG') or rel in ['промт.txt', 'tools/check_consistency.py']:
                continue
            issues = check_file(fpath)
            all_issues.extend(issues)

    return all_issues

if __name__ == "__main__":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    print("Проверка согласованности проекта...")
    issues = check_consistency()

    if issues:
        print(f"\nНайдено проблем: {len(issues)}")
        for issue in issues:
            print(f"  ✗ {issue}")
        sys.exit(1)
    else:
        print("\n✓ Все проверки пройдены")
        sys.exit(0)