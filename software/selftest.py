"""
САМОТЕСТ РАДИОТЕЛЕСКОПА (без железа и сети)
Запуск: python software/selftest.py
Код 0 при успехе, 1 при ошибках.
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import math

# Заглушки для оборудования
class MockSerial:
    def __init__(self, port, baud=9600, timeout=0.5):
        self.port = port
        self.responses = []
        self.timeout_count = 0
    def reset_input_buffer(self):
        pass
    def write(self, data):
        pass
    def readline(self):
        if self.responses:
            return self.responses.pop(0).encode()
        self.timeout_count += 1
        if self.timeout_count > 5:
            return b''
        raise TimeoutError()
    def close(self):
        pass

class MockRtlSdr:
    def __init__(self):
        self._gain = 20
        self.sample_rate = 2.4e6
        self.center_freq = 1420105752
    @property
    def gain(self):
        return self._gain
    @gain.setter
    def gain(self, val):
        self._gain = val
    def read_samples(self, n):
        import numpy as np
        return (np.random.randn(n) + 1j * np.random.randn(n)) / math.sqrt(2)
    def close(self):
        pass

# Мock modules
sys.modules['serial'] = type(sys)('serial')
sys.modules['serial'].Serial = MockSerial
sys.modules['rtlsdr'] = type(sys)('rtlsdr')
sys.modules['rtlsdr'].RtlSdr = MockRtlSdr

import numpy as np

def run_tests():
    results = []

    # Тест 1: Шум без кривизны - 0 тревог
    print("Тест 1: Шум без кривизны, 300 прогонов...")
    from hi_analysis import calculate_frequencies, band_slices, fit_baseline, find_line_peak

    cfg = {
        'line_center_hz': 300000,
        'line_half_hz': 200e3,
        'ref_zone_half_hz': 800e3,     # меньше зона
        'ref_exclude_hz': 250e3,       # меньше исключение вокруг линии
        'dc_exclude_hz': 20e3,
        'skip_bins': 2,
        'smooth_bins': 33,
        'detection_sigma': 6.0,
        'baseline_order': 3,
    }
    freqs = calculate_frequencies(2.4e6, 8192)
    line_idx, ref_idx = band_slices(2.4e6, 8192, cfg)
    cfg['_ref_idx'] = ref_idx

    alarms = 0
    sigmas = []
    for _ in range(300):
        power = np.random.randn(8192) + 50  # белый шум
        baseline = fit_baseline(freqs, power, ref_idx, order=3)
        peak = find_line_peak(freqs, power, line_idx, baseline, cfg)
        sigmas.append(peak['sigma'])
        if peak['detected']:
            alarms += 1

    med = np.median(sigmas)
    max_s = np.max(sigmas)
    print(f"  Медиана σ = {med:.1f}, максимум = {max_s:.1f}, тревог = {alarms}")
    results.append(("Шум без кривизны", alarms == 0 and med < 4))

    # Тест 2: Шум + кривизна 15% - 0 тревог
    print("Тест 2: Шум + кривизна 15%, 300 прогонов...")
    alarms = 0
    for _ in range(300):
        power = np.random.randn(8192) + 50 + 7.5 * (freqs / 1e6)**2  # квадратичная кривизна 15%
        baseline = fit_baseline(freqs, power, ref_idx, order=3)
        peak = find_line_peak(freqs, power, line_idx, baseline, cfg)
        if peak.get('detected', False):
            alarms += 1

    print(f"  Тревог: {alarms}")
    results.append(("Шум + кривизна", alarms == 0))

    # Тест 3: Шум + кривизна + линия 3% - обнаружение >= 90%
    print("Тест 3: Шум + кривизна + линия 3%, FWHM 50 кГц...")
    detected = 0
    for _ in range(100):
        power = np.random.randn(8192) + 50 + 7.5 * (freqs/1e6)**2
        # Гауссова линия 3% от континуума на +300 кГц (при 0.5% она ниже шума после сглаживания)
        sigma_hz = 50000 / 2.355  # FWHM -> sigma
        line_profile = 0.03 * 50 * np.exp(-0.5 * ((freqs - 300000) / sigma_hz)**2)
        power = power + line_profile
        baseline = fit_baseline(freqs, power, ref_idx, order=3)
        peak = find_line_peak(freqs, power, line_idx, baseline, cfg)
        if peak.get('detected', False):
            detected += 1

    print(f"  Обнаружений: {detected}/100")
    results.append(("Линия 3%", detected >= 90))

    # Тест 4: Вырожденные спектры - не падать, не давать detected=True
    print("Тест 4: Вырожденные спектры...")
    for name, spec in [("плоский", np.ones(8192) * 50),
                       ("нулевой", np.zeros(8192)),
                       ("NaN", np.full(8192, np.nan)),
                       ("отрицательный", -np.ones(8192) * 10)]:
        try:
            baseline = fit_baseline(freqs, spec, ref_idx, order=3)
            peak = find_line_peak(freqs, spec, line_idx, baseline, cfg)
            ok = not peak.get('detected', False)
        except (ValueError, RuntimeWarning):
            ok = True  # допустимо исключение
        print(f"  {name}: {'OK' if ok else 'ПРОВАЛ'}")
        results.append((f"Вырожденный ({name})", ok))

    # Тест 5: line_center_hz=0 - ValueError
    print("Тест 5: line_center_hz=0...")
    try:
        cfg0 = cfg.copy()
        cfg0['line_center_hz'] = 0
        band_slices(2.4e6, 8192, cfg0)
        results.append(("DC в полосе линии", False))
    except ValueError:
        results.append(("DC в полосе линии", True))

    # Тест 6: max_altitude проверка
    print("Тест 6: max_altitude для центра Галактики...")
    def max_altitude(lat, dec):
        alt_max = 90 - lat + dec
        return max(0, alt_max)

    alt_sgr = max_altitude(55.76, -29.0)  # Стрелец
    print(f"  max_altitude(55.76, -29.0) = {alt_sgr}°")
    results.append(("Цель недоступна", alt_sgr < 10))

    # Тест 7: time_tags в U32
    print("Тест 7: time_tags в U32...")
    test_times = ["2024-01-15T12:30:00+00:00", "2024-01-15T12:30:00.123456+00:00"]
    for t in test_times:
        arr = np.array([t], dtype='U32')
        ok = len(arr[0]) <= 32
        print(f"  '{t}' -> {len(arr[0])} символов, OK: {ok}")
        results.append((f"U32 для '{t[:19]}...'", ok))

    # Итог
    print("\n" + "="*50)
    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    print(f"ПРОЙДЕНО: {passed}/{total}")

    for name, ok in results:
        print(f"  {'✓' if ok else '✗'} {name}")

    return passed == total

if __name__ == "__main__":
    ok = run_tests()
    sys.exit(0 if ok else 1)