-- Optional O1 (D52): keep the checker's full analysis next to the victim-supplied message.
-- score_band = LIKELY_SCAM | UNCLEAR | LIKELY_GENUINE; analysis_json = cues, identifiers, score, top terms
-- exactly as /message/analyze returned them. Both NULL if the checker was not available:
-- the message is still stored, because it is the victim's evidence, not the checker's.
-- There is deliberately no transaction column: a message is attached to a CASE only (TC15).
ALTER TABLE message_evidence
  ADD COLUMN score_band VARCHAR(20) NULL AFTER score,
  ADD COLUMN analysis_json JSON NULL AFTER cues_json;
