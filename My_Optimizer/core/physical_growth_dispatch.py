"""Small shared helpers for routing growth from measured impedance-region error."""

import cmath
import math

import numpy as np

from microstrip import lambda_g_mm, z0_from_w


def _target_samples(region):
    return [complex(float(s['r']), float(s['x'])) if isinstance(s, dict)
            else complex(float(s[0]), float(s[1])) for s in region]


def _gamma(z):
    return (z - 50) / (z + 50)


def normalized_region_deficit(response_points, target_points, grid_step_ohm, *, samples_by_freq=None):
    """Return maximum excess Gamma-distance beyond one half-cell of target resolution.

    The target is a discrete R/X sweep.  A candidate within half a grid-cell of the
    nearest measured sample is treated as resolution-limited, not as a physical miss.
    The first-order map is |dGamma/dZ| = 100 / |Z + 50|^2.
    """
    step = float(grid_step_ohm)
    if not math.isfinite(step) or step <= 0:
        raise ValueError('阻抗区域网格步长必须为正数')
    if samples_by_freq is None:
        samples_by_freq = {round(float(p['freq_ghz']), 9): (_target_samples(p['region']), None)
                           for p in target_points if p.get('region')}
    details = []
    for response in response_points:
        freq = round(float(response['freq_ghz']), 9)
        samples = samples_by_freq.get(freq)
        if not samples or len(samples[0]) == 0:
            raise ValueError(f'{freq:g} GHz 缺少有效阻抗目标区域')
        raw_z = response.get('z_source', response.get('z_actual', response.get('z_predicted')))
        if raw_z is None:
            raise ValueError(f'{freq:g} GHz 缺少实际阻抗，不能按网格分辨率判误差')
        z_actual = complex(*raw_z)
        gamma_actual = _gamma(z_actual)
        if not cmath.isfinite(gamma_actual):
            raise ValueError(f'{freq:g} GHz Smith 反射系数非有限')
        impedances, gammas = samples
        if gammas is None:
            nearest = min(impedances, key=lambda z: abs(gamma_actual - _gamma(z)))
        else:
            nearest = impedances[int(np.argmin(abs(gamma_actual - gammas)))]
        denominator = abs(nearest + 50) ** 2
        if not math.isfinite(denominator) or denominator <= 0:
            raise ValueError(f'{freq:g} GHz 目标阻抗无法映射到Gamma平面')
        tolerance = 100.0 * step / (math.sqrt(2.0) * denominator)
        distance = float(response['distance'])
        if not math.isfinite(distance) or not math.isfinite(tolerance) or tolerance <= 0:
            raise ValueError(f'{freq:g} GHz 阻抗区域距离/容差无效')
        excess = max(0.0, distance - tolerance)
        nearest_gamma = _gamma(nearest)
        direction = nearest_gamma - gamma_actual
        details.append(dict(freq_ghz=freq, distance_gamma=distance,
                            gamma=[gamma_actual.real, gamma_actual.imag],
                            target_gamma=[nearest_gamma.real, nearest_gamma.imag],
                            target_impedance_ohm=[nearest.real, nearest.imag],
                            direction=[direction.real, direction.imag],
                            resolution_tolerance_gamma=tolerance,
                            normalized_excess=excess / tolerance))
    if not details:
        raise ValueError('没有可用于生长判决的阻抗区域响应')
    return dict(max_normalized_excess=max(p['normalized_excess'] for p in details),
                grid_step_ohm=step,
                tolerance='half-cell R/X grid mapped to Gamma using |dGamma/dZ|',
                points=details)


def smith_search_priority(points, target, grid_step, parent_direction=(), *, samples_by_freq=None):
    """Rank by predicted band-wide deficit and carry the per-frequency projections."""
    deficit = normalized_region_deficit(points, target, grid_step, samples_by_freq=samples_by_freq)
    parent = {p['freq_ghz']: p for p in parent_direction}
    for point in deficit['points']:
        start = parent.get(point['freq_ghz'])
        if start is not None:
            move = complex(*point['gamma']) - complex(*start['gamma'])
            direction = complex(*start['direction'])
            projection = float((direction.conjugate() * move).real)
            point.update(target_projection=projection, predicted_displacement=[move.real, move.imag],
                         parent_normalized_excess=start['normalized_excess'],
                         orientation='toward' if projection > 1e-12 else 'away' if projection < -1e-12 else 'neutral')
    return deficit


def worst_frequency_direction(parent, prediction, uncertainty):
    """Return an auditable decision using a measured residual radius in the Γ plane."""
    if not parent or not any(p['normalized_excess'] > 0 for p in parent):
        return dict(skip=False, reason='target_met', frequencies=[])
    if uncertainty is None or not math.isfinite(uncertainty) or uncertainty < 0:
        return dict(skip=False, reason='uncalibrated', frequencies=[])
    predicted = {p['freq_ghz']: p for p in prediction}
    if len(prediction) != len(parent) or predicted.keys() != {p['freq_ghz'] for p in parent}:
        return dict(skip=False, reason='incomplete_prediction', frequencies=[])
    worst = max(p['normalized_excess'] for p in parent)
    margin = max(uncertainty, 1e-12)
    checks = []
    for start in parent:
        tolerance = start['resolution_tolerance_gamma']
        if start['normalized_excess'] <= 0 or (worst-start['normalized_excess'])*tolerance > margin:
            continue
        candidate = predicted[start['freq_ghz']]
        direction = abs(complex(*start['direction']))
        projection = candidate.get('target_projection')
        along = projection/direction if projection is not None and direction > 0 else None
        increase = candidate['distance_gamma']-start['distance_gamma']
        away = along is not None and math.isfinite(along) and math.isfinite(increase) and along < -margin and increase > margin
        checks.append(dict(freq_ghz=start['freq_ghz'], parent_normalized_excess=start['normalized_excess'],
                           along_target_gamma=along, distance_increase_gamma=increase, away=away))
    skip = bool(checks) and all(p['away'] for p in checks)
    return dict(skip=skip, reason='worst_frequency_away' if skip else 'retained',
                uncertainty_gamma=margin, frequencies=checks)


def line_tracks(width, target, s_params=None, loads=None):
    """Compose line propagation, 50-ohm normalization and the terminated probe.

    Return (beta, a, b, c, d) for Gamma(L)=(a*u+b)/(c*u+d), u=exp(-2j*beta*L).
    A missing load map denotes an open branch. A missing probe denotes a direct line.
    """
    zc = z0_from_w(width)
    shift = (zc - 50) / (zc + 50)
    tracks = []
    for item in target:
        freq = round(float(item['freq_ghz']), 2)
        if s_params is not None and freq not in s_params:
            raise ValueError(f'两端口探针缺少 {freq:g} GHz')
        s11, s12, s21, s22 = s_params[freq] if s_params is not None else (0, 1, 1, 0)
        if not all(cmath.isfinite(z) for z in (s11, s12, s21, s22)):
            raise ValueError(f'两端口探针 {freq:g} GHz 含非有限数据')
        load = loads[freq] if loads is not None else None
        reflected = (load - zc) / (load + zc) if load is not None else 1
        beta = 2 * math.pi / max(.1, lambda_g_mm(float(item['freq_ghz']), width))
        c = (shift - s22) * reflected
        d = 1 - s22 * shift
        coupling = s12 * s21
        tracks.append((beta, s11*c + coupling*reflected, s11*d + coupling*shift, c, d))
    return tracks


def _track_gamma(track, length):
    beta, a, b, c, d = track
    phase = cmath.exp(-2j * beta * length)
    denominator = c*phase + d
    if abs(denominator) < 1e-12:
        raise ValueError('两端口终接接近奇异，无法计算尺寸初值')
    return (a*phase + b) / denominator


def _goals(target):
    return [np.array([_gamma(z) for z in _target_samples(p['region'])]) for p in target]


def track_points(tracks, length, target, goals=None):
    points = []
    for track, source, samples in zip(tracks, target, _goals(target) if goals is None else goals):
        gamma = _track_gamma(track, length)
        if not cmath.isfinite(gamma) or abs(1-gamma) < 1e-12:
            raise ValueError(f"预测器件端阻抗无效于 {source['freq_ghz']:g} GHz")
        z = 50 * (1+gamma) / (1-gamma)
        points.append(dict(freq_ghz=float(source['freq_ghz']), z_predicted=[z.real, z.imag],
                           distance=float(np.min(abs(gamma-samples)))))
    return points


def _arc_minimum(track, samples, left, right):
    beta, a, b, c, d = track
    scale = abs(d)**2 - abs(c)**2
    if scale <= 1e-9 * max(abs(d)**2, abs(c)**2, 1):
        return 0.0
    center = (b * d.conjugate() - a * c.conjugate()) / scale
    radius = abs(a*d-b*c) / scale
    distance = abs(abs(samples-center)-radius)
    if radius < 1e-9 or 2*beta*(right-left) >= math.tau - 1e-9:
        return float(np.min(distance))
    start, end = _track_gamma(track,left), _track_gamma(track,right)
    endpoint = np.minimum(abs(samples-start), abs(samples-end))
    start_angle = cmath.phase(start-center)
    sweep = (start_angle - cmath.phase(end-center)) % math.tau
    if sweep < 1e-9:
        return float(np.min(distance))
    radial = (start_angle - np.angle(samples-center)) % math.tau
    on_arc = (radial <= sweep+1e-9) | (radial >= math.tau-1e-9)
    return float(np.min(np.where(on_arc, np.minimum(endpoint,distance), endpoint)))


def search_smith_grid(width_lengths, build_tracks, target, score, improves, *, checks=None,
                      family, parent_direction=(), on_event=None, primary_tolerance=0.0):
    """Screen analytic intervals against the incumbent of the original grid prefix.

    Directions order physical evaluation inside each width. Selection replays the
    original grid order because epsilon-based comparisons need not be transitive.
    On the first live probe of each family, compare against its exhaustive grid
    before allowing reduction. A failed comparison retains the exhaustive path.
    """
    import config

    verifying = checks is not None and family not in checks
    screening = verifying or (checks is not None and checks.get(family, False))
    guided = checks is not None
    goals = _goals(target)
    samples_by_freq = {round(float(p['freq_ghz']), 9): (_target_samples(p['region']), gamma)
                       for p, gamma in zip(target, goals)}
    best = exhaustive = None
    planned = evaluated = skipped = replay = bounds = 0

    for width, lengths in width_lengths:
        planned += len(lengths)
        tracks = build_tracks(width)
        # The trunk comparator can accept a small increase in worst distance on a mean tie.
        # Account for every earlier grid point before declaring a width-relative bound inert.
        safe_margin = len(lengths) * primary_tolerance + 1.1e-5
        cache = {}

        def evaluate(length):
            if length not in cache:
                points = track_points(tracks, length, target, goals)
                cache[length] = (width, length, score([p['distance'] for p in points], width, length), points)
            return cache[length]

        def lower(interval):
            nonlocal bounds
            bounds += 1
            lo, hi = min(interval), max(interval)
            # Conservative slack covers complex arithmetic at the projected points.
            return score([max(0.0, _arc_minimum(t, g, lo, hi) - 1e-8)
                          for t,g in zip(tracks, goals)], width, None)

        def behind(bound):
            return bool(bound is not None and best is not None and
                        bound[0] > best[2][0] + safe_margin)

        groups = []
        whole_bound = lower(lengths) if screening and best is not None and len(lengths)>1 else None
        if behind(whole_bound):
            groups.append((lengths, whole_bound, True, None))
        else:
            block_size = max(2, math.ceil(len(lengths)/4)) if guided else len(lengths)
            for i in range(0, len(lengths), block_size):
                interval = lengths[i:i+block_size]
                bound = lower(interval) if screening and best is not None and len(interval)>1 else None
                prune = behind(bound)
                priority = None
                if guided and not prune:
                    anchor = evaluate(interval[len(interval)//2])
                    priority = smith_search_priority(anchor[3], target, config.PULL_FINE_STEP_OHM,
                                                     parent_direction, samples_by_freq=samples_by_freq)
                groups.append((interval, bound, prune, priority))

        order = sorted(range(len(groups)), key=lambda i: (
            groups[i][2], round(groups[i][3]['max_normalized_excess'], 8) if groups[i][3] else 0,
            cache[groups[i][0][len(groups[i][0])//2]][2] if groups[i][3] else (), i))
        for rank, index in enumerate(order, 1):
            interval, bound, prune, priority = groups[index]
            if prune:
                skipped += len(interval)
            else:
                for length in interval:
                    evaluate(length)
            if on_event:
                on_event(dict(action='smith_interval', family=family, width_mm=width,
                    length_range_mm=[min(interval),max(interval)], grid_points=len(interval),
                    original_interval=index+1, priority_rank=rank, direction=priority,
                    score_lower_bound=bound, incumbent=best[2] if best else None,
                    margin_on_primary_score=safe_margin,
                    reason='lower_bound_outside_incumbent_tolerance' if prune else 'retained_for_evaluation',
                    status=('replay_only' if verifying else 'pruned') if prune else 'evaluated'))
        evaluated += len(cache)
        for interval, _, prune, _ in groups:
            for length in interval:
                if not prune:
                    candidate = cache[length]
                    if best is None or improves(candidate[2], best[2]):
                        best = candidate
                if verifying:
                    if length not in cache:
                        replay += 1
                    candidate = evaluate(length)
                    if exhaustive is None or improves(candidate[2], exhaustive[2]):
                        exhaustive = candidate

    if best is None:
        raise ValueError('主干或支路尺寸网格无有效候选')
    if verifying:
        matched = best[:3] == exhaustive[:3]
        if skipped or not matched:
            checks[family] = matched
        if on_event:
            on_event(dict(action='smith_replay', family=family, matched=matched, replay_grid_points=replay,
                          pruning_exercised=bool(skipped), pruning_enabled=checks.get(family, False),
                          screened_dimensions=list(best[:2]), original_dimensions=list(exhaustive[:2]),
                          screened_score=list(best[2]), original_score=list(exhaustive[2])))
        best = exhaustive
    return best, dict(grid_points=planned, numeric_search_count=evaluated+replay,
                      arc_bound_checks=bounds, pruned_grid_points=0 if verifying else skipped,
                      replay_grid_points=replay, pruning_verified=checks.get(family) if checks is not None else None)
