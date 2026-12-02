"""The Number Picker's range rule (`wheel-range-picker`), shared by flowkit and verify-config.

A port of the Flow Builder's range rule, which the transform service runs on every
wheel: it shows the normalized range and reports each written number it moved in one
`wheel_range_adjusted` warning. The Flow Builder stores only normalized ranges, so a moved
number means the config was written elsewhere and the device shows something else.
"""
import math

GRID = 0.25          # every number sits on this grid: the SDKs select the row equal to the value
WHEEL_HEIGHT = 200   # the wheel itself, five 40 pt rows, on every surface
MAX_ROWS = 1000      # the iOS wheel builds a view per row
DEFAULTS = {'min': 0, 'max': 100, 'step': 1, 'defaultValue': 50}

LABELS = {'min': 'Min', 'max': 'Max', 'step': 'Step', 'defaultValue': 'Default'}
REASONS = {
    'grid': 'numbers go in quarters: 0.25, 0.5, 1…',
    'step-not-positive': 'Step must be above 0',
    'whole-step': 'with a whole Step every row is a whole number',
    'last-row': 'Max is Min plus whole Steps',
    'two-rows': 'the wheel needs at least two rows',
    'max-rows': f'a wheel has at most {MAX_ROWS} rows',
    'nearest-row': 'Default is the nearest row',
}


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _js_round(x):
    return math.floor(x + 0.5)   # JavaScript Math.round: halves go up, not to even


def _snap(v):
    return _js_round(v / GRID) * GRID


def _is_whole(v):
    return float(v).is_integer()


def _show(v):
    return str(int(v)) if _is_whole(v) else repr(float(v))


def explain(props):
    """(range, changes): the range the device shows, and each written number it differs from.

    `range` is {min, max, step, defaultValue}; each change is (key, written, shown, reason). A key
    that is missing or not a finite number takes the default and is not a change.
    """
    props = props or {}
    changes = []

    def note(key, to, reason):
        frm = props.get(key)
        if _number(frm) and frm != to:
            changes.append((key, frm, to, reason()))

    req_step = props['step'] if _number(props.get('step')) else DEFAULTS['step']
    step = max(GRID, _snap(req_step)) if req_step > 0 else DEFAULTS['step']
    note('step', step, lambda: 'grid' if req_step > 0 else 'step-not-positive')

    grid_min = _snap(props['min'] if _number(props.get('min')) else DEFAULTS['min'])
    lo = math.ceil(grid_min) if _is_whole(step) else grid_min
    note('min', lo, lambda: 'grid' if lo == grid_min else 'whole-step')

    req_max = _snap(props['max'] if _number(props.get('max')) else DEFAULTS['max'])
    whole = math.floor((req_max - lo) / step)
    steps = min(max(1, whole), MAX_ROWS - 1)
    hi = lo + steps * step

    def max_reason():
        if hi == req_max:
            return 'grid'
        if whole < 1:
            return 'two-rows'
        return 'max-rows' if whole > steps else 'last-row'
    note('max', hi, max_reason)

    req_def = props['defaultValue'] if _number(props.get('defaultValue')) else DEFAULTS['defaultValue']
    index = min(max(0, _js_round((req_def - lo) / step)), steps)
    default = lo + index * step
    note('defaultValue', default, lambda: 'nearest-row')

    def clean(v):
        return int(v) if _is_whole(v) else v
    shown = {'min': lo, 'max': hi, 'step': step, 'defaultValue': default}
    return ({k: clean(v) for k, v in shown.items()},
            [(k, frm, clean(to), why) for k, frm, to, why in changes])


def describe(change):
    """One change in the Flow Builder's words: `Min 35.5 → 36 (with a whole Step every row is a
    whole number)` — the text of the `wheel_range_adjusted` warning."""
    key, frm, to, reason = change
    return f'{LABELS[key]} {_show(frm)} → {_show(to)} ({REASONS[reason]})'
