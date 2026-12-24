#ifndef WAVE33_VISUAL_OPPOSITE_CONFLICT_MQH
#define WAVE33_VISUAL_OPPOSITE_CONFLICT_MQH
#include "Types.mqh"

// This is an as-of decision over two CURRENT candidates. Chart-line crossings,
// price overlap, candidate age order and shared endpoints are not conditions.
bool W33ConfirmedOppositeLegEligible(const W33Setup &s,const bool submitted,
                                     const datetime knownAt)
  {
   if(knownAt<=0 || !s.active || !s.wave1_peak_fixed || s.wave1_extension_pending ||
      submitted || s.position_open || s.order_sent_at>0 || s.fill_at>0 ||
      s.connected_opposite_cancelled || s.setup_id=="" || s.symbol=="" ||
      (s.direction!=1 && s.direction!=-1)) return false;
   if(s.candidate_detected_at<=0 || s.candidate_detected_at>knownAt ||
      s.upper_break_confirmed_at<=0 || s.upper_break_confirmed_at>knownAt ||
      s.wave1_start_known_at<=0 || s.wave1_start_known_at>knownAt ||
      s.wave1_peak_known_at<=0 || s.wave1_peak_known_at>knownAt ||
      s.last_updated_at>knownAt) return false;
   if(s.wave1_start_time<=0 || s.wave1_peak_time<=s.wave1_start_time ||
      s.wave1_start_time>s.wave1_start_known_at ||
      s.wave1_peak_time>s.wave1_peak_known_at ||
      !MathIsValidNumber(s.wave1_start_price) || !MathIsValidNumber(s.wave1_peak_price)) return false;
   double span=s.direction*(s.wave1_peak_price-s.wave1_start_price);
   return MathIsValidNumber(span) && span>0;
  }

// Validate EVERYTHING before either mutation. Submitted or filled trades retain
// their own lifecycle, and existing connected-endpoint provenance is untouched.
bool W33InvalidateConfirmedOppositePair(W33Setup &a,W33Setup &b,
                                       const bool aSubmitted,const bool bSubmitted,
                                       const datetime knownAt)
  {
   if(!W33ConfirmedOppositeLegEligible(a,aSubmitted,knownAt) ||
      !W33ConfirmedOppositeLegEligible(b,bSubmitted,knownAt) ||
      a.setup_id==b.setup_id || b.direction!=-a.direction ||
      a.symbol!=b.symbol || a.upper_tf!=b.upper_tf || a.lower_tf!=b.lower_tf) return false;
   a.active=false;b.active=false;
   a.entry_status="INVALIDATED";b.entry_status="INVALIDATED";
   a.skip_reason="OPPOSITE_CONFIRMED_W1_CONFLICT";
   b.skip_reason="OPPOSITE_CONFIRMED_W1_CONFLICT";
   a.last_updated_at=knownAt;b.last_updated_at=knownAt;
   return true;
  }
#endif
