# 現行cap347件：入口時点の特徴量inventory

判定：**時点・coverage監査済み／戦略の有効性は未検証**。現行cap ONの347件（204勝143敗）を対象にする。元の経済的対照再現は未達で、記述的診断の隔離扱いを維持する。

## 固定6群の直接取得元

| 群 | 定義・取得元 | coverage |
|---|---|---:|
| 売買方向 | ORDERのLONG/SHORT | 347 |
| 注文時TP/R | d×(TP−入口) / [d×(入口−元SL)]、ORDER値のみ | 347 |
| spread/R | ORDER spread_points/risk_points | 347 |
| 元SL/M5 ATR | 元SL価格幅/SMA14(TR)、closed_atとknown_atがORDER以下のM5のみ | 347 |
| ①内部の往復度 | ORDER時の既存backtrack_ratio、既存0.5境界のみ | 有効299・不明48 |
| ①所要時間 | ORDERで既知のpeak_time−start_time、分 | 347 |

M5 ATRはSMA14 of TRの定義で、Wilder型iATRと同値とは呼ばない。17件のATR窓は非5分間隔を含み、14観測足と固定70分を混同しない。①所要時間は全347件で正、両anchorのknown_atもORDER以下。

## ORDER snapshotは発注前

現行EAはPublishでchop→prior context→ledgerの順に記録し、SubmitFixedOrderではEmit(ORDER)直後にOrderSendする。chopはそのeventのpivot追加より先に既知prefixを評価する。全347 filled IDにつきORDERは1行で、ORDER時刻は最初のfill以下。

chopのORDERは全347件で評価時刻がORDERへ一致し、path/両anchorのknown_atがORDER以下。233 CHOPPY、66 CLEAN、48 UNAVAILABLE。全48不明はSAME_TIME_HIGH_LOW_AMBIGUOUSで、出力ratio0をCLEANとして補完してはいけない。全事件の最後のchop行はEXIT後の情報を含み得るので使わない。event_serialもobserverローカルで、別CSVのserialと同じglobal時系列と見なさない。

## 今回の固定6群へ追加しないもの

native H1 ER12は347/347 validでdecision_at=ORDER、last_close<=ORDER。174件はgap_count>0で、13確定終値・12区間は12実時間ではない。前のER0.25比較のOFF判定を守り、今回の閾値救済には使わない。

prior contextはORDER347行すべてCLEAR/blocked0。near1は239件、near0は108件で、near自体は一定ではない。239件はFINAL_TP_NOT_BEYOND_BAND、108件はWAVE1_NOT_NEAR_PRIOR_BAND。source/latest close/all candidatesのknown時刻はすべてORDER以下だが、nearは追加の第7特徴になるため今回の計画へ混ぜない。HTF線も入口asofなら取得可能だが、保有後の最新線状態を入口特徴へ戻さない。

## 旧表を現行347件へ移植しない

旧all_features.csvは100件のJanuary/native_jan集団で、現行ID overlapは28件だけ。annual_h1_directionとannual_extensionは各353件の旧2020集団でoverlap0。列名が似ていても現行347の説明変数と勝敗へ直接結合できない。過去の広い特徴探索のラベルを現行capへ持ち込まない。

前のH1 ER、H1チャネル内一律除外、H1突破待ち、100特徴の広い探索は採用未達または不採用。今回の結果を見て既存の失敗条件の閾値を調整し直さない。各根拠と入力SHAは[JSON](feature_inventory.json)に保存した。

採用用filterではなく、まず勝ちを失う件数・残す負け・33救済勝ちの保持を同じ分母で調べる材料とする。新規EA・native実行・閾値最適化・2026保護期間の利用は行っていない。
