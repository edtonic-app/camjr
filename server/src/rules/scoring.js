// The mastery rules (rule version mastery-rule/1), ported from app/core/scoring.py (Python) so that Windows, Mac and the
// website all get the same answer from the server. Pure functions: evidence in, status out. No database here.
//
// Rule summary (product rules, not official Cambridge thresholds):
//   * Only accepted evidence counts. Pending-review, rejected and superseded evidence never enters a confirmed score.
//   * Objective % = accepted marks earned / accepted marks available over independent (unhinted) attempts.
//   * A "qualifying assessment" is a session's set of accepted, independent, authoritative, certain items with purpose
//     'assessment' for the objective.  < 60% needs_review;  60-79% practising;  >= 80% demonstrated_understanding (provisional).
//   * Mastery is confirmed by a second qualifying assessment >= 80% on a later calendar day, sharing no question with the
//     first, with at least one item in an unfamiliar context.
//   * After confirmation, retrieval probes come at 7, 14, 30, 60, 90 days. A failed probe keeps the confirmation but flags decline.
//   * Bloom's-level percentages are separate; a level with no valid evidence is null ("Not assessed"), never 0%.
//
// Times are whole seconds since 1970. "A later calendar day" needs the child's day, so the day is cut at midnight in
// dayOffset seconds east of UTC (default India, +5:30). The Python app used the computer's own clock for this.

export const MASTERY_RULE_VERSION = 'mastery-rule/1';
export const RETENTION_STEPS = [7, 14, 30, 60, 90];
export const BLOOM_ORDER = ['remember', 'understand', 'apply', 'analyse', 'evaluate', 'create'];
export const DEFAULT_DAY_OFFSET = 19800;
const DAY = 86400;

// Python's "{x:.0f}": halves go to the even number (62.5 -> "62"), JavaScript's toFixed goes up.
export function whole(x) {
  let r = Math.round(x);
  if (Math.abs(x % 1) === 0.5) r = 2 * Math.round(x / 2);
  return String(r);
}

// Only equal-or-not matters, so the normalised text itself is the id (Python used a short hash of it).
export function questionId(row) {
  if (row.question_key) return 'key:' + row.question_key;
  const text = row.question_text || row.generated_text || row.task_instructions || '';
  return 'txt:' + text.toLowerCase().replace(/[^\p{L}\p{N}_]+/gu, ' ').trim();
}

// One stored evidence row -> the shape the rules read. (Port of evidence_rows' mapping.)
export function prepare(raw) {
  // complete / part / not_yet; a record with marks instead is read the same way. Rules count complete answers.
  const max = raw.accepted_marks_available || 0;
  const result = ['complete', 'part', 'not_yet'].includes(raw.result) ? raw.result
    : max <= 0 ? null : (raw.accepted_marks_awarded || 0) >= max ? 'complete' : (raw.accepted_marks_awarded || 0) > 0 ? 'part' : 'not_yet';
  const awarded = result === 'complete' ? 1 : 0;
  const available = result ? 1 : 0;
  return {
    evidence_id: raw.evidence_id ?? 0, session_id: raw.session_id, session_date: raw.session_date ?? 0,
    purpose: raw.purpose, review_status: raw.review_status, support_level: raw.support_level,
    unfamiliar_context: !!raw.unfamiliar_context, bloom_level: raw.bloom_level ?? null,
    awarded, available, qid: questionId(raw),
    eligible: raw.review_status === 'accepted' && raw.support_level === 'independent' && !!raw.item_authoritative
      && !raw.uncertain && (available || 0) > 0,
  };
}

const sortRows = (rows) => [...rows].sort((a, b) => (a.session_date - b.session_date) || (a.evidence_id - b.evidence_id));

function pct(rows) {
  let avail = 0;
  for (const r of rows) avail += r.available || 0;
  if (avail <= 0) return null;
  let got = 0;
  for (const r of rows) got += r.awarded || 0;
  return 100 * got / avail;
}

function groupSessions(rows) {
  const groups = new Map();
  for (const r of rows) {
    let g = groups.get(r.session_id);
    if (!g) { g = { session_id: r.session_id, date: r.session_date, rows: [] }; groups.set(r.session_id, g); }
    g.rows.push(r);
  }
  const out = [];
  for (const g of groups.values()) {
    g.pct = pct(g.rows);                             // used to decide only; never saved or shown
    g.said = `${g.rows.reduce((n, r) => n + (r.awarded || 0), 0)} of ${g.rows.reduce((n, r) => n + (r.available || 0), 0)} answers complete`;
    g.qids = new Set(g.rows.map((r) => r.qid));
    g.unfamiliar = g.rows.some((r) => r.unfamiliar_context);
    if (g.pct !== null) out.push(g);
  }
  out.sort((a, b) => a.date - b.date);
  return out;
}

export function bloomBreakdown(rows) {
  const out = {};
  for (const level of BLOOM_ORDER) {
    const lv = rows.filter((r) => r.review_status === 'accepted' && r.support_level === 'independent'
      && r.bloom_level === level && (r.available || 0) > 0);
    out[level] = lv.length ? pct(lv) : null;
  }
  return out;
}

const shares = (a, b) => { for (const x of a) if (b.has(x)) return true; return false; };

// Derive the status fields for one objective from its (prepared) evidence rows.
export function evaluate(inputRows, activityCount = 0, now = Math.floor(Date.now() / 1000), dayOffset = DEFAULT_DAY_OFFSET) {
  const rows = sortRows(inputRows);
  const day = (t) => Math.floor((t + dayOffset) / DAY);
  const accepted = rows.filter((r) => r.review_status === 'accepted');
  const pending = rows.filter((r) => r.review_status === 'pending_review').length;
  const indep = accepted.filter((r) => r.support_level === 'independent' && (r.available || 0) > 0);
  const assess = groupSessions(accepted.filter((r) => r.eligible && r.purpose === 'assessment'));
  const res = {
    status: 'not_started', mastery_stage: 'none', overall_score_pct: null, latest_score_pct: null,
    provisional_at: null, confirmed_at: null, ever_confirmed: 0, retention_status: 'n/a', retention_interval_days: null,
    next_review_at: null, consecutive_low: 0, conflict_flag: 0, pending_review_count: pending, status_reason: '',
    evidence_count: accepted.length,
    last_evidence_at: accepted.length ? Math.max(...accepted.map((r) => r.session_date)) : null,
  };

  const latest = assess.length ? assess[assess.length - 1] : null;
  let low = 0;
  for (let i = assess.length - 1; i >= 0; i -= 1) {
    if (assess[i].pct < 60) low += 1; else break;
  }
  res.consecutive_low = low;
  if (assess.length >= 2) {
    const a = assess[assess.length - 2], b = assess[assess.length - 1];
    if (Math.abs(a.pct - b.pct) >= 40 && Math.floor((b.date - a.date) / DAY) <= 14) res.conflict_flag = 1;
  }

  // Mastery confirmation: the first pair of assessments that fit the rule.
  let confirmedAt = null;
  for (let i = 0; i < assess.length && confirmedAt === null; i += 1) {
    const a = assess[i];
    if (a.pct < 80) continue;
    for (const b of assess.slice(i + 1)) {
      if (b.pct >= 80 && day(b.date) > day(a.date) && !shares(a.qids, b.qids) && b.unfamiliar) { confirmedAt = b.date; break; }
    }
  }
  const firstProvGroup = assess.find((g) => g.pct >= 80);
  const firstProv = firstProvGroup ? firstProvGroup.date : null;

  if (res.conflict_flag) {
    res.status = 'needs_review';
    res.status_reason = 'Conflicting recent results: a short diagnostic is recommended before any status change.';
  } else if (latest) {
    if (latest.pct < 60) {
      res.status = 'needs_review';
      res.status_reason = `Latest assessment: ${latest.said}. Revisit the identified gaps.`;
    } else if (latest.pct < 80) {
      res.status = 'practising';
      res.status_reason = `Latest assessment: ${latest.said}. Continue targeted practice.`;
    } else {
      res.status = 'demonstrated_understanding';
      res.status_reason = `Latest assessment: ${latest.said}.`;
    }
  } else if (indep.length) {
    res.status = 'practising';
    res.status_reason = 'Independent practice recorded; no qualifying assessment yet.';
  } else if (accepted.length || activityCount || pending) {
    res.status = 'introduced';
    res.status_reason = 'Introduced; no independent evidence yet.' + (pending ? ` ${pending} item(s) awaiting review.` : '');
  } else {
    res.status_reason = 'No activity recorded yet.';
  }

  if (latest && latest.pct >= 80) {
    res.mastery_stage = 'provisional';
    res.provisional_at = firstProv ?? latest.date;
  }
  if (confirmedAt !== null) {
    res.ever_confirmed = 1;
    res.confirmed_at = confirmedAt;
    if (latest && latest.pct >= 80 && !res.conflict_flag) {
      res.mastery_stage = 'confirmed';
      res.status_reason = 'Mastery confirmed by a second, fresh assessment on a later day.';
    } else if (res.mastery_stage !== 'provisional') {
      res.status_reason += ' Mastery was confirmed earlier; the latest result is weaker, so targeted review is scheduled.';
    }
  }

  // Retention checks after confirmation.
  if (confirmedAt !== null) {
    const retr = groupSessions(accepted.filter((r) => r.eligible && r.purpose === 'retrieval' && r.session_date > confirmedAt));
    let step = 0;
    let nextAt = confirmedAt + RETENTION_STEPS[0] * DAY;
    let state = 'scheduled';
    for (const g of retr) {
      if (g.pct >= 80) {
        state = 'retained';
        step = Math.min(step + 1, RETENTION_STEPS.length - 1);
        nextAt = g.date + RETENTION_STEPS[step] * DAY;
      } else {
        state = 'declined';
        step = 0;
        nextAt = g.date + 3 * DAY;
      }
    }
    if (state === 'declined') {
      res.status = 'needs_review';
      if (res.mastery_stage === 'confirmed') res.mastery_stage = 'provisional';
      res.status_reason = 'Retention check not complete enough. Historical mastery is kept on record; targeted review is recommended.';
    } else if (nextAt <= now) {
      state = 'due';
    }
    res.retention_status = state;
    res.retention_interval_days = RETENTION_STEPS[step];
    res.next_review_at = nextAt;
  }
  return res;
}
