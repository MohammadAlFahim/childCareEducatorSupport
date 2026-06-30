// Client mirror of grounding.lifecycle.can_export: nothing is exportable while any ERROR remains
// or any FLAG sits on a segment the educator hasn't reviewed. Document-level flags are advisory.

import type { Segment, Validation } from "./types";

export interface GateResult {
  ready: boolean;
  reasons: string[];
}

export function canExport(validation: Validation, segments: Segment[]): GateResult {
  const reasons: string[] = [];
  for (const issue of validation.issues) {
    if (issue.severity === "error") {
      reasons.push(`Unresolved error: ${issue.code} — ${issue.message}`);
    } else if (issue.severity === "flag" && issue.segment_index !== null) {
      const seg = segments[issue.segment_index];
      if (!seg?.reviewed) {
        reasons.push(`Segment ${issue.segment_index} needs review: ${issue.message}`);
      }
    }
  }
  return { ready: reasons.length === 0, reasons };
}

export function issuesForSegment(validation: Validation, index: number): typeof validation.issues {
  return validation.issues.filter((i) => i.segment_index === index);
}
