"""
АНАЛИЗ СПЕКТРА ЛИНИИ HI (общий для auto_scanner.py и spectrum_recorder.py)
Радиотелескоп "Водород-1420"

Схема: LO сдвинут от линии (линия на +line_center_hz от центра SDR), поэтому
DC-пик RTL-SDR не попадает в полосу поиска.

Базовая линия: полином (по умолчанию 3-й степени) по ШИРОКОЙ опорной зоне
|f| < ref_zone_half_hz, исключая DC (±dc_exclude_hz) и зону линии (±ref_exclude_hz).
Нормировка частоты к МГц для корректной работы polyfit.

Шум: MAD остатков в опорной зоне после вычитания базовой линии.
Это учитывает и статистику, и систематику (неровности АЧХ).

Пик считается обнаруженным при sigma >= detection_sigma.
"""

import numpy as np

# Ключи настроек
REQUIRED_KEYS = ('line_center_hz', 'line_half_hz',
                 'ref_zone_half_hz', 'ref_exclude_hz',
                 'dc_exclude_hz', 'skip_bins', 'smooth_bins', 'detection_sigma',
                 'baseline_order')


def calculate_frequencies(fs, n):
    """Частоты FFT-бинов относительно центральной частоты SDR (после fftshift)."""
    return np.fft.fftshift(np.fft.fftfreq(n, 1 / fs))


def band_slices(fs, n, cfg):
    """Индексы бинов полосы линии и широкой опорной зоны (после fftshift).

    Возвращает (line_idx, ref_idx). Опорная зона: |f| < ref_zone_half_hz,
    исключая DC и зону линии.
    """
    for key in REQUIRED_KEYS:
        if key not in cfg:
            raise KeyError(f"в настройках нет ключа '{key}'")

    freqs = calculate_frequencies(fs, n)
    bin_hz = fs / n
    c = n // 2
    lc = int(round(cfg['line_center_hz'] / bin_hz))
    lh = int(round(cfg['line_half_hz'] / bin_hz))
    line_idx = np.arange(c + lc - lh, c + lc + lh + 1)
    if line_idx[0] < 0 or line_idx[-1] >= n:
        raise ValueError("полоса поиска линии выходит за пределы спектра")

    # Проверка: DC не должен попадать в полосу линии
    if np.any(np.abs(freqs[line_idx]) < cfg['skip_bins'] * bin_hz):
        raise ValueError("DC-пик попадает в полосу линии")

    # Широкая опорная зона: |f| < ref_zone_half_hz. Всё сравнивается в Гц
    # (freqs в Гц): вне DC (±dc_exclude_hz) и вне зоны линии (±ref_exclude_hz
    # вокруг line_center_hz).
    ref_mask = (np.abs(freqs) < cfg['ref_zone_half_hz']) & (np.abs(freqs) > cfg['dc_exclude_hz'])
    ref_mask &= np.abs(freqs - cfg['line_center_hz']) > cfg['ref_exclude_hz']

    ref_idx = np.where(ref_mask)[0]
    if len(ref_idx) < 20:
        raise ValueError("опорная зона слишком узкая")

    return line_idx, ref_idx


def fit_baseline(freqs, power, ref_idx, order=3):
    """Полиномиальная базовая линия по опорной зоне (МНК), массив длины power.

    Ось x нормизуется к МГц для корректной работы polyfit.
    """
    x = freqs[ref_idx] / 1e6  # МГц
    y = power[ref_idx]
    coeffs = np.polyfit(x, y, order)
    x_all = freqs / 1e6
    return np.polyval(coeffs, x_all)


def find_line_peak(freqs, power, line_idx, baseline, cfg):
    """Поиск пика линии со статистической оценкой.

    Шум оценивается по остаткам в опорной зоне (MAD).
    Это учитывает и статистику, и систематику (неровности АЧХ).

    Возвращает словарь:
        peak_idx          индекс пика в полном спектре
        peak_freq         частота пика относительно центра SDR, Гц
        peak_power        сглаженная мощность в пике
        baseline_power    базовая линия в точке пика
        excess            сглаженное превышение над базовой линией в пике
        sigma             excess / шум (в единицах σ)
        integrated_power  сумма превышений в бинах, где сглаженный спектр > 2σ
        detected          sigma >= detection_sigma
    """
    k = max(1, int(cfg['smooth_bins']))

    # Проверка на валидность
    if not np.all(np.isfinite(power)):
        nan = float('nan')
        return {'valid': False, 'error': 'нечисловые значения', 'peak_idx': 0,
                'peak_freq': nan, 'peak_power': nan, 'baseline_power': nan,
                'excess': nan, 'sigma': nan, 'integrated_power': nan,
                'detected': False}

    excess = power[line_idx] - baseline[line_idx]
    if len(excess) < 3 * k:
        raise ValueError("полоса поиска слишком узкая для заданного smooth_bins")

    # Сглаживание
    if k > 1:
        sm = np.convolve(excess, np.ones(k) / k, mode='valid')
        centers = line_idx[k // 2: k // 2 + len(sm)]
    else:
        sm = excess
        centers = line_idx

    # Шум по остаткам в опорной зоне (MAD)
    # ref_idx передаётся через cfg для обратной совместимости или вычисляется заново
    ref_idx = cfg.get('_ref_idx', None)
    if ref_idx is not None and len(ref_idx) > k:
        residuals = power[ref_idx] - baseline[ref_idx]
        sm_ref = np.convolve(residuals, np.ones(k) / k, mode='valid')
        if len(sm_ref) > k:
            noise = 1.4826 * np.median(np.abs(sm_ref - np.median(sm_ref)))
        else:
            noise = np.std(residuals)
    else:
        # Фоллбек: статистический шум по разностям
        if len(sm) > k:
            d = sm[k:] - sm[:-k]
            noise = 1.4826 * np.median(np.abs(d - np.median(d))) / np.sqrt(2)
        else:
            noise = 1.0

    # Минимальный порог
    noise = max(noise, 1e-6 * abs(float(np.median(baseline))), 1e-30)

    p = int(np.argmax(sm))
    peak_idx = int(centers[p])
    base_at_peak = float(baseline[peak_idx])
    sigma = float(sm[p] / noise)
    significant = sm > 2 * noise
    return {
        'valid': True,
        'peak_idx': peak_idx,
        'peak_freq': float(freqs[peak_idx]),
        'peak_power': base_at_peak + float(sm[p]),
        'baseline_power': base_at_peak,
        'excess': float(sm[p]),
        'sigma': sigma,
        'integrated_power': float(np.sum(sm[significant])),
        'detected': bool(sigma >= cfg['detection_sigma']),
    }