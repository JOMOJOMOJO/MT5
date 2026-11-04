# 固定比較の定義

全判定はORDER以前の既知情報のみ。EMA/TR等のnative差はREADME参照。

- `h1_ema_against`: H1 EMA20/50 against entry; >=50 complete H1 bars。元列 `h1_ema20_alignment`。
- `h4_ema_against`: H4 EMA20/50 against entry; >=50 complete H4 bars。元列 `h4_ema20_alignment`。
- `h1_slope3_against`: EMA20[-1]-EMA20[-4], entry-direction, <0。元列 `h1_ema20_slope3_atr`。
- `h4_slope3_against`: H4 EMA20[-1]-EMA20[-4], entry-direction, <0。元列 `h4_ema20_slope3_atr`。
- `h1_native_er12_low`: Native H1 13 closes, ER12<=0.25; exact logged window。元列 `h1_native_er12`。
- `h1_native_momentum3_against`: Native last closed H1 close minus 3 bars earlier, entry-direction, <0。元列 `h1_native_momentum3_signed`。
- `h1_last_body_against`: Latest complete H1 body opposite entry。元列 `h1_body_signed`。
- `h4_last_body_against`: Latest complete H4 body opposite entry。元列 `h4_body_signed`。
- `h1_rejection_wick50`: LONG upper wick / range >=0.5; SHORT lower wick。元列 `h1_entry_facing_wick_ratio`。
- `h4_rejection_wick50`: LONG upper wick / range >=0.5; SHORT lower wick。元列 `h4_entry_facing_wick_ratio`。
- `h1_vol_expansion15`: SMA(TR,14)/SMA(TR,50)>=1.5; not Wilder ATR。元列 `h1_atr14_to_atr50`。
- `h4_vol_expansion15`: H4 SMA(TR,14)/SMA(TR,50)>=1.5; not Wilder ATR。元列 `h4_atr14_to_atr50`。
- `h1_outer_quartile24`: Order planned entry in directional outer quartile of last24 complete H1 range。元列 `h1_directional_position24`。
- `h4_outer_quartile24`: Order planned entry in directional outer quartile of last24 complete H4 range。元列 `h4_directional_position24`。
- `h1_stretched1atr`: Order planned entry >=1 SMA(TR,14) beyond EMA20 in entry direction。元列 `h1_close_to_ema20_atr`。
- `h1_native_structure_against`: Existing ORDER H1 structure; available only with >=2 known highs and lows in original run。元列 `h1_native_log_structure`。
- `h1_native_structure_range`: Existing ORDER H1 RANGE; cold startup kept missing。元列 `h1_native_log_structure`。
- `h1_context_structure_against`: Last2 native archived known H1 highs/lows both oppose; prior-run history may be included。元列 `h1_context_structure_alignment`。
- `h4_context_structure_against`: Last2 complete-aggregate H4 strict left/right2 pivots both oppose。元列 `h4_context_structure_alignment`。
- `h1_known_obstacle_inside1r`: Nearest known native archived H1 high/low ahead <=1 planned risk R; requires >=2 highs/lows。元列 `h1_context_obstacle_inside1r`。
- `h4_known_obstacle_inside1r`: Nearest known complete-aggregate H4 pivot ahead <=1 planned R; requires >=2 highs/lows。元列 `h4_context_obstacle_inside1r`。
- `h1_prior_retest5pct`: Prior H1 pivot source before W1 origin within0.05*W1span of W1 peak。元列 `h1_context_prior_retest5pct`。
- `h4_prior_retest5pct`: Prior H4 strict pivot source before W1 origin within0.05*W1span of W1 peak。元列 `h4_context_prior_retest5pct`。
- `ea_obstacle_inside1r`: Original EA nearest obstacle (multiTF/W1) ahead within planned1R; actual logged candidate only。元列 `ea_nearest_obstacle_r_planned`。
