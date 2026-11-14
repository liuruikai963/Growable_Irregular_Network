"""Small shared helpers for routing growth from measured impedance-region error."""

import math


def normalized_region_deficit(response_points, target_points, grid_step_ohm):
    """Return maximum excess Gamma-distance beyond one half-cell of target resolution.

    The target is a discrete R/X sweep.  A candidate within half a grid-cell of the
    nearest measured sample is treated as resolution-limited, not as a physical miss.
    The first-order map is |dGamma/dZ| = 100 / |Z + 50|^2.
    """
    step = float(grid_step_ohm)
    if not math.isfinite(step) or step <= 0:
        raise ValueError('阻抗区域网格步长必须为正数')
    targets = {round(float(p['freq_ghz']), 9): p for p in target_points}
    details = []
    for response in response_points:
        freq = round(float(response['freq_ghz']), 9)
        target = targets.get(freq)
        if target is None or not target.get('region'):
            raise ValueError(f'{freq:g} GHz 缺少有效阻抗目标区域')
        raw_z = response.get('z_source', response.get('z_actual'))
        if raw_z is None:
            raise ValueError(f'{freq:g} GHz 缺少实际阻抗，不能按网格分辨率判误差')
        z_actual = complex(*raw_z)
        gamma_actual = (z_actual - 50) / (z_actual + 50)
        samples = [(complex(float(s['r']), float(s['x'])), s) for s in target['region']]
        nearest, _ = min(samples, key=lambda item: abs(gamma_actual - (item[0] - 50) / (item[0] + 50)))
        denominator = abs(nearest + 50) ** 2
        if not math.isfinite(denominator) or denominator <= 0:
            raise ValueError(f'{freq:g} GHz 目标阻抗无法映射到Gamma平面')
        tolerance = 100.0 * step / (math.sqrt(2.0) * denominator)
        distance = float(response['distance'])
        if not math.isfinite(distance) or not math.isfinite(tolerance) or tolerance <= 0:
            raise ValueError(f'{freq:g} GHz 阻抗区域距离/容差无效')
        excess = max(0.0, distance - tolerance)
        details.append(dict(freq_ghz=freq, distance_gamma=distance,
                            resolution_tolerance_gamma=tolerance,
                            normalized_excess=excess / tolerance))
    if not details:
        raise ValueError('没有可用于生长判决的阻抗区域响应')
    return dict(max_normalized_excess=max(p['normalized_excess'] for p in details),
                grid_step_ohm=step,
                tolerance='half-cell R/X grid mapped to Gamma using |dGamma/dZ|',
                points=details)
