"""One fixed shallow-tree diagnostic; no grid search or trading actions."""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier,export_text,plot_tree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from winner_screen import metrics

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
OUT=BASE/'combination'

def main():
 OUT.mkdir(exist_ok=True)
 source=BASE/'multiyear/features_with_labels.csv';f=pd.read_csv(source)
 num=list(pd.read_csv(BASE/'multiyear/registry.csv').feature)
 cats=['native_h1_direction','lower_stage','lower_recognition','trigger_type','source_hour6','source_weekday','side']
 data=f[num+cats].copy()
 for k in cats:data[k]=data[k].fillna('MISSING').astype(str)
 pred=[];tables=[];models={};fig,axes=plt.subplots(3,1,figsize=(18,17))
 for rr in [1,2,3]:
  train=(f.year==2020)&f[f'rr{rr}_status'].isin(['CONFIRMED_WIN','CONFIRMED_LOSS'])
  prep=ColumnTransformer([('num',SimpleImputer(strategy='median',add_indicator=True),num),('cat',OneHotEncoder(handle_unknown='ignore',sparse_output=False),cats)])
  xtrain=prep.fit_transform(data.loc[train]);x=prep.transform(data)
  y=f.loc[train,f'rr{rr}_status'].eq('CONFIRMED_WIN').astype(int)
  model=DecisionTreeClassifier(max_depth=2,min_samples_leaf=30,criterion='gini',random_state=332028)
  model.fit(xtrain,y);prob=model.predict_proba(x)[:,1];leaf=model.apply(x)
  chosen=prob>1/(rr+1)
  names=list(prep.get_feature_names_out())
  # Independently walk serialized arrays, including sklearn float32 conversion.
  tr=model.tree_;walk=[]
  for xx in x.astype(np.float32):
   node=0
   while tr.children_left[node]!=tr.children_right[node]:
    node=tr.children_left[node] if xx[tr.feature[node]]<=tr.threshold[node] else tr.children_right[node]
   walk.append(node)
  assert np.array_equal(walk,leaf)
  for i,t in f.iterrows():pred.append(dict(sample_id=t.sample_id,year=int(t.year),direction=t.direction,rr=rr,leaf=int(leaf[i]),training_resolved_probability=float(prob[i]),selected=bool(chosen[i])))
  descriptions=export_text(model,feature_names=names,decimals=8)
  (OUT/f'rr{rr}_tree.txt').write_text(descriptions,encoding='utf-8')
  plot_tree(model,feature_names=[z.replace('num__','').replace('cat__','') for z in names],class_names=['SL','TP'],filled=True,rounded=True,fontsize=8,ax=axes[rr-1])
  axes[rr-1].set_title(f'RR{rr}: 2020 resolved labels only; depth2 / minleaf30 / no tuning')
  models[str(rr)]={'features':names,'children_left':tr.children_left.tolist(),'children_right':tr.children_right.tolist(),'feature':tr.feature.tolist(),'threshold':tr.threshold.tolist(),'value':tr.value.tolist(),'train_n':int(train.sum()),'train_id_sha256':hashlib.sha256('\n'.join(f.loc[train,'sample_id']).encode()).hexdigest(),'selected_leaf_ids':sorted(set(int(q) for q in leaf[chosen]))}
  for year,g in f.groupby('year'):
   for side in ['ALL','LONG','SHORT']:
    h=g if side=='ALL' else g.loc[g.direction==side]
    for selection in ['ALL','SELECTED','NOT_SELECTED']:
     sub=h if selection=='ALL' else h.loc[chosen[h.index] if selection=='SELECTED' else ~chosen[h.index]]
     tables.append(dict(rr=rr,year=int(year),side=side,selection=selection,leaf='ALL',**metrics(sub,rr)))
    for l in sorted(set(leaf)):
     sub=h.loc[leaf[h.index]==l]
     tables.append(dict(rr=rr,year=int(year),side=side,selection='LEAF',leaf=str(l),**metrics(sub,rr)))
  print(rr,models[str(rr)]['train_n'],models[str(rr)]['selected_leaf_ids'],flush=True)
 fig.tight_layout();fig.savefig(OUT/'fixed_trees.png',dpi=140);plt.close(fig)
 pd.DataFrame(pred).to_csv(OUT/'all_predictions.csv',index=False)
 table=pd.DataFrame(tables);table.to_csv(OUT/'all_year_cells.csv',index=False)
 decisions=[]
 for rr in [1,2,3]:
  v=table.loc[(table.rr==rr)&table.year.isin([2023,2024])&(table.side=='ALL')&(table.selection=='SELECTED')]
  decisions.append(dict(rr=rr,both_year_n_ge20=bool((v.n>=20).all()),both_year_lower_above_gross_be=bool((v.p_lower>1/(rr+1)).all()),both_year_realized_mean_positive=bool((v.realized_mean_r>0).all())))
 pd.DataFrame(decisions).to_csv(OUT/'decisions.csv',index=False)
 (OUT/'model_arrays.json').write_text(json.dumps(models,indent=2),encoding='utf-8')
 result=dict(status='PASS_DIAGNOSTIC_NO_ADOPTION',entries=len(f),features_numeric=len(num),features_categorical=len(cats),
  model='DecisionTreeClassifier max_depth2 min_samples_leaf30 gini seed332028',label='resolved_TP_vs_SL_only; probabilities conditional on resolution; test includes unresolved',
  train_year=2020,validation_years=[2023,2024],different_version_supplement=2025,
  no_hyperparameter_search=True,serialized_tree_walk_checks=3*len(f),decisions=decisions,
  source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
  limitations=['additionalexplorationafterunivariatevalidationinspection','samearchiveandcensoringquoteEX5limits','gross_p_proxy_not_actual_net_probability','train-selected_leaves_not_reselected_in_validation','feature_importance_not_causation'],no_EA_changes=True,no_MT5_launch=True)
 (OUT/'audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 print(json.dumps(result));print(table.loc[(table.side=='ALL')&(table.selection=='SELECTED'),['rr','year','n','w','p_lower','p_upper','realized_mean_r']].to_string(index=False))

if __name__=='__main__':main()
