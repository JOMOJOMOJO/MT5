"""Run identical RR1 statistics on native-source sensitivity, separately."""
import json
import htf_wave1_rr1_statistics as study


def main():
    study.OUT=study.OUT/'native_sensitivity'
    # Same flags, thresholds and 2020-first nomination policy. No outcome-driven
    # source offset or geometry rescue; raw clock/OHLC match was checked first.
    study.discovery()
    study.validation()
    result={'arm':'NATIVE_HISTORY_SOURCE_SENSITIVITY','same_primary_features':study.FEATURES,
        'same_selection_policy':True,'thresholds_changed':False,
        'reference_comparison':'reference_comparison.json',
        'not_independent_oos':True,'native_ea_or_tester_started':False,
        'limits':'Current cached native OHLC; conservative availability reconstructed from saved M1; historical revisions and missing tick execution remain.'}
    (study.OUT/'statistics_arm.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
