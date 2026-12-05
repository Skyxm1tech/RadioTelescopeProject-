# Руководство по использованию ПО
Радиотелескоп "Водород-1420"

## Установка

```bash
cd software
pip install -r ../requirements.txt
```

Требования:
- Python 3.13 (проверено)
- numpy, matplotlib, pyrtlsdr, pyserial
- astropy: опционально (нужен только для галактических координат l, b)

---

## 1. Тестирование без оборудования

### selftest.py
Проверка алгоритмов без SDR и Arduino.

```bash
python selftest.py
```

Результат: должны пройти все 11 проверок (код возврата 0, в конце строка `ПРОЙДЕНО: 11/11`).

---

## 2. Запись спектра

### spectrum_recorder.py
Одиночная запись спектра с интеграцией.

```bash
# Запись 5 минут (2.4 MS/s)
python spectrum_recorder.py --seconds 300

# Короткая запись для теста
python spectrum_recorder.py --seconds 60

# Тест без SDR (искусственный шум)
python spectrum_recorder.py --no-signal --seconds 20

# Без ключа --seconds: 100 усреднений (~0.34 с), только быстрая проверка связи с SDR
python spectrum_recorder.py
```

Ключи:
- `--seconds N` - время интеграции в секундах. Без ключа берётся `num_averages = 100`
  из SETTINGS (~0.34 с): для реального наблюдения всегда задавайте `--seconds`
- `--gain N` - усиление (по умолчанию 20 дБ)
- `--no-signal` - без SDR, искусственный шум (pyrtlsdr не нужен)
- `--bias-tee` - включить питание LNA через bias-T (RTL-SDR Blog v4)

Выходные файлы: `recordings/spectrum_YYYY-MM-DD_HH-MM-SS.npz` и `.png`

### Чтение данных

```python
import numpy as np

data = np.load('recordings/spectrum_2026-11-08_12-30-00.npz')
print(data.files)  # ['freqs', 'spectrum', 'center_freq', 'sample_rate']

freqs = data['freqs']          # абсолютные частоты, Гц
spectrum = data['spectrum']    # усреднённая мощность (отн. ед.)
```

Базовая линия, σ и признак обнаружения в файл не сохраняются: они печатаются в
консоль, а при необходимости пересчитываются через `hi_analysis.py`.

---

## 3. Сканирование неба

### auto_scanner.py
Автоматическое сканирование сетки az/alt.

```bash
# Тестовый режим (6 точек по 3 секунды)
python auto_scanner.py --test

# Режим без сигнала (алгоритм без SDR)
python auto_scanner.py --no-signal

# Полный скан (параметры из SETTINGS)
python auto_scanner.py --port COM3
```

Ключи:
- `--port COM3` - порт Arduino (по умолчанию COM3, для Linux /dev/ttyUSB0)
- `--test` - тестовый режим: 6 точек по 3 секунды
- `--no-signal` - без SDR, искусственный шум
- `--integration N` - секунд на точку (по умолчанию 300)
- `--lat N` - широта наблюдателя
- `--lon N` - долгота наблюдателя
- `--bias-tee` - включить питание LNA через bias-T
- `--resume FILE` - зарезервирован: ключ принимается, но продолжение скана пока не
  реализовано (скан начинается заново)

### Выходные файлы

```
skymaps/
├── skymap_2026-11-08_12-30.npz   # данные
└── skymap_2026-11-08_12-30.png   # карта
```

### Чтение результатов сканирования

```python
import numpy as np

data = np.load('skymaps/skymap_2026-11-08_12-30.npz')
print(data.files)
# карта: 'data', 'sigma', 'az', 'alt', 'time_tags', 'galactic_l', 'galactic_b'
# полные спектры (если save_spectra=True): 'spectra_az', 'spectra_alt', 'spectra_time',
#   'spectra_power', 'spectra_freqs', 'spectra_sigma', 'spectra_detected',
#   'spectra_duration', 'spectra_wall_duration'

# Карта
data_map = data['data']  # (alt, az) - отношение пик/база в дБ
sigma_map = data['sigma']

# Координаты
az_vals = data['az']
alt_vals = data['alt']

# Галактические координаты
gal_l = data['galactic_l']
gal_b = data['galactic_b']

# Время каждой точки
times = data['time_tags']

# Статистика
print(f"Точек с линией: {np.sum(sigma_map >= 6.0)}")
```

---

## 4. Управление телескопом вручную

### telescope_controller.py
Проверка связи с Arduino и серво. Интерактивного режима и аргументов командной
строки нет: порт задаётся константой `SERIAL_PORT` в начале файла.

```bash
python telescope_controller.py
```

Скрипт последовательно наводит телескоп на (az, alt) = (0, 45), (90, 45), (180, 45)
и печатает ответы `POS` от Arduino. Для своих позиций используйте
`TelescopeController.set_position(az, alt)` из Python.

---

## Настройки

Основные параметры в `auto_scanner.py`, словарь `SETTINGS`:

```python
SETTINGS = {
    'serial_port': 'COM3',        # порт Arduino
    'center_freq': 1420105752,    # LO частота (1420.105752 МГц)
    'sample_rate': 2.4e6,         # 2.4 MS/s
    'gain': 20,                   # усиление RTL-SDR

    'line_center_hz': 300000,     # линия на +300 кГц от LO
    'line_half_hz': 200e3,        # полоса поиска ±200 кГц

    'ref_zone_half_hz': 1.1e6,    # опорная зона |f| < 1.1 МГц от LO
    'ref_exclude_hz': 550e3,      # исключить зону линии
    'dc_exclude_hz': 20e3,        # исключить DC
    'baseline_order': 3,          # полином базовой линии

    'smooth_bins': 9,             # сглаживание
    'detection_sigma': 6.0,       # порог обнаружения

    'az_start': 0, 'az_end': 181, 'az_step': 15,
    'alt_values': [10, 25, 40, 55, 70, 80],

    'integration_time': 300,      # секунд на точку

    'bias_tee': False,            # питание LNA

    'observer_lat': 55.7558,      # координаты для l,b
    'observer_lon': 37.6173,
}
```

---

## Возможные проблемы

### "ModuleNotFoundError: No module named 'rtlsdr'"
```bash
pip install pyrtlsdr
```

### "Serial port not found"
- Проверьте порт: Windows - `COM3`, Linux - `/dev/ttyUSB0`
- Проверьте подключение Arduino

### "Arduino not responding"
- Проверьте скорость 9600 baud
- Проверьте прошивку: SET -> POS протокол

### Низкая чувствительность
- Проверьте питание LNA (bias-T или внешнее)
- Проверьте усиление (начните с 20 дБ и поднимайте, пока шум заметно не поднимется
  над уровнем шума АЦП; клиппинг и паразитные линии означают перегрузку: уменьшите)
- Проверьте антенну (BiQuad в фокусе, рефлектор 20×20 см)

### Паразитные линии
- Уменьшите gain
- Добавьте SAW-фильтр 1420 МГц

---

## Быстрые команды

```bash
# Тест алгоритмов
python selftest.py

# Тест без оборудования
python auto_scanner.py --test --no-signal

# Запись 1 минута
python spectrum_recorder.py --seconds 60

# Сканирование (тест)
python auto_scanner.py --test
```