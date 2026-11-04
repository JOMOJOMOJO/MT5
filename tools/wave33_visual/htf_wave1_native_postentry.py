"""Same frozen-line path diagnostic on saved native-source sensitivity."""
import json
import htf_wave1_rr1_postentry as study


def main():
    study.STUDY = study.STUDY / 'native_sensitivity'
    study.OUT = study.STUDY / 'postentry'
    study.main()
    path = study.OUT / 'audit.json'
    result = json.loads(path.read_text(encoding='utf-8'))
    result['arm'] = 'NATIVE_HISTORY_SOURCE_SENSITIVITY'
    result['limitations'] = [x for x in result['limitations'] if not x.startswith('source H1/H4 primary')]
    result['limitations'].append('Current native source candles; availability conservatively reconstructed from saved M1; not historical native availability or untouched OOS.')
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
