#ifndef WAVE33_RELATIVE_COST_RISK_AUDIT_MQH
#define WAVE33_RELATIVE_COST_RISK_AUDIT_MQH
int g_relative_file=INVALID_HANDLE;
bool RelativeRiskOpen()
  {
   g_relative_file=FileOpen(g_tag+"_relative_cost_risk.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_relative_file==INVALID_HANDLE)return false;
   FileWrite(g_relative_file,"observed_at","setup_id","phase","enabled","direction","entry_now","original_sl","request_spread_points","request_risk_points","ratio","threshold","scale","base_budget","effective_budget","raw_lots","volume","volume_min","volume_step","volume_max","initial_risk_money","filled_volume","closed_volume","position_id","one_lot_loss","reason");
   return true;
  }
void RelativeRiskLog(const int i,const W33Setup &s,const string phase,const string reason="")
  {
   if(g_relative_file==INVALID_HANDLE || i<0 || i>=ArraySize(g_records))return;
   W33RelativeCostRiskResult r=g_records[i].relative_cost_plan;
   FileWrite(g_relative_file,W33Time(TimeCurrent()),s.setup_id,phase,InpReduceHighRelativeCostRisk,s.direction,
      DoubleToString(s.entry_price,12),DoubleToString(g_records[i].initial_sl_price,12),DoubleToString(r.spread_points,12),DoubleToString(r.risk_points,12),
      DoubleToString(r.ratio,16),DoubleToString(InpRelativeCostThreshold,16),DoubleToString(r.scale,12),DoubleToString(r.base_budget,12),DoubleToString(r.effective_budget,12),
      DoubleToString(g_records[i].relative_raw_lots,12),DoubleToString(g_records[i].relative_volume,8),
      DoubleToString(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN),8),DoubleToString(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP),8),DoubleToString(SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX),8),
      DoubleToString(g_records[i].initial_risk_money,12),DoubleToString(g_records[i].filled_volume,8),DoubleToString(g_records[i].exit_volume,8),g_records[i].position_id,DoubleToString(g_records[i].relative_one_lot_loss,12),reason==""?r.reason:reason);
   FileFlush(g_relative_file);
  }
void RelativeRiskClose(){if(g_relative_file!=INVALID_HANDLE){FileClose(g_relative_file);g_relative_file=INVALID_HANDLE;}}
#endif
