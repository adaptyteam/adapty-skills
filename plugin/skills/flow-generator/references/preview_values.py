"""The rules for a saved `previewValues` map, shared by flowkit and verify-config.py."""
import re

MODES = ('is_free_trial', 'is_pay_up_front', 'is_pay_as_you_go')
# The builder takes these from its Preview settings and the preview device, never from the map.
DEVICE_CONTEXT = ('system.platform', 'system.region', 'system.language')
_MODE_KEY = re.compile(r'^(.+)\.(' + '|'.join(MODES) + r')$')


def issues(values, *, all_flags=False):
    """Why a saved map would preview a state no device shows, one line each. `all_flags` also asks
    for all three payment flags of a product once one is written (flowkit's own writes)."""
    if not isinstance(values, dict):
        return [f'previewValues is one object of variable id to value, not {type(values).__name__}']
    out, modes = [], {}
    for key, value in values.items():
        if key in DEVICE_CONTEXT:
            out.append(f'previewValues has {key}: the builder takes it from its Preview settings, '
                       f'not this map. For a render, pass it in SAMPLES=')
        elif isinstance(value, bool) or isinstance(value, (str, int, float)):
            m = _MODE_KEY.match(key)
            if m:
                if not isinstance(value, bool):
                    out.append(f'previewValues {key} is a boolean, not {value!r}')
                modes.setdefault(m.group(1), {})[m.group(2)] = value
        else:
            out.append(f'previewValues {key} is a string, a number or a boolean, not {value!r}')
    for product, flags in modes.items():
        on = [f for f in MODES if flags.get(f) is True]
        if len(on) > 1:
            out.append(f'previewValues: {product} has {" and ".join(on)} true; a device has one '
                       f'payment mode. Set one true and the other two false')
        elif all_flags and len(flags) < len(MODES):
            out.append(f'previewValues: {product} sets {", ".join(sorted(flags))} only; write all '
                       f'three of {", ".join(MODES)} (one true, or all false for no offer)')
    return out
