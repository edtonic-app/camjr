// Fixed facts and the report's data format. The learner's app reads the report, so these are code, not wording:
// the wording about how to fill it in is Studio's. They match app/core/prompts.py and app/core/reports.py
// (tests/test_server_format.py checks that).

export const SUBJECT_NAMES = {
  "MATH": "Mathematics",
  "ENG": "English",
  "SCI": "Science"
};

export const SESSION_TYPES = {
  "tutoring": "Tutoring - learn and practise the objective",
  "practice": "Practice - consolidate with varied questions",
  "diagnosis": "Diagnosis - find what is causing difficulty",
  "reassessment": "Reassessment - fresh questions to confirm understanding",
  "retrieval": "Retrieval - check retention of a mastered objective"
};

export const ENGLISH_SPEC_DEFAULT = {
  "text_type": "non-fiction article",
  "purpose": "to inform and persuade",
  "audience": "readers aged 13-15",
  "length": "550-700 words",
  "difficulty": "Stage 9 reading level; some complex and compound-complex sentences",
  "vocabulary_targets": "",
  "grammar_targets": "",
  "context": "an unfamiliar, age-appropriate topic",
  "constraints": "original text written for this session; no copyrighted passages"
};

export const PURPOSE_GUIDE = {
  "tutoring": "Label items 'practice' or 'worked_example' while teaching, 'assessment' only for the independent check with no hints, and 'retrieval' for warm-up questions on earlier work.",
  "practice": "Label practice questions 'practice' and warm-up questions on earlier work 'retrieval'.",
  "diagnosis": "Label diagnostic questions 'diagnostic'.",
  "reassessment": "Label the fresh assessment questions 'assessment' and mark at least one with unfamiliar_context true.",
  "retrieval": "Label the retention questions 'retrieval'."
};

export const WORKFLOW_ID = "claude-s9/1";

export const REPORT_EXAMPLE = {
  "MATH": {
    "workflow": "claude-s9/1",
    "report_schema": "s9-report/1",
    "session_ref": "{{REF}}",
    "subject": "MATH",
    "session_type": "{{TYPE}}",
    "model": "<model name/version or unknown>",
    "duration_minutes": null,
    "objectives_addressed": [
      "{{LO}}"
    ],
    "activities": [],
    "items": [
      {
        "item_id": "Q1",
        "lo_code": "{{LO}}",
        "origin": "ai_generated",
        "question_key": null,
        "question_text": "<exact question you asked>",
        "modelled_on": [
          "<example key>"
        ],
        "tutor_mark_scheme": "<your mark points, e.g. M1 ... A1 ...>",
        "stretch": false,
        "purpose": "practice|assessment|diagnostic|retrieval|worked_example",
        "fresh": true,
        "unfamiliar_context": false,
        "student_answer": "<student's final answer verbatim>",
        "student_working": "<working verbatim or null>",
        "answer_correct": true,
        "working_valid": true,
        "result": "complete|part|not_yet",
        "units_correct": null,
        "calculator_used": false,
        "support_level": "independent|nudge|scaffold|worked_step|worked_solution",
        "error_classification": "none|calculation_slip|conceptual|procedural|reading_interpretation|uncertain",
        "marking_rationale": "<criterion or mark-scheme point used>",
        "proposed_bloom": "apply",
        "uncertain": false,
        "uncertainty_reason": null
      }
    ],
    "errors_observed": [
      {
        "item_id": "Q1",
        "lo_code": "{{LO}}",
        "error_type": "<short label>",
        "description": "<what the student did>",
        "diagnosis_status": "observed|inferred|uncertain",
        "kind": "misconception|method|calculation|reading|writing|unsure"
      }
    ],
    "summary": {
      "practised": "",
      "strengths": "",
      "gaps": "",
      "next_step": "",
      "student_well": "<one or two kind sentences to the learner: what went well>",
      "student_next": "<one or two kind sentences to the learner: what to practise next>"
    },
    "uncertainty_notes": []
  },
  "ENG": {
    "workflow": "claude-s9/1",
    "report_schema": "s9-report/1",
    "session_ref": "{{REF}}",
    "subject": "ENG",
    "session_type": "{{TYPE}}",
    "model": "<model name/version or unknown>",
    "duration_minutes": null,
    "objectives_addressed": [
      "{{LO}}"
    ],
    "activities": [],
    "items": [
      {
        "item_id": "T1",
        "lo_code": "{{LO}}",
        "task_type": "reading_comprehension|inference|writing|vocabulary|grammar|language_analysis|other",
        "purpose": "practice|assessment|diagnostic|retrieval|worked_example",
        "fresh": true,
        "passage_reused": false,
        "unfamiliar_context": false,
        "generated_text": "<the exact passage (with its line numbers) or task text you wrote>",
        "modelled_on": [
          "<example key>"
        ],
        "tutor_mark_scheme": "<your marking points>",
        "stretch": false,
        "task_instructions": "<instructions given to the student>",
        "student_response": "<student's response verbatim>",
        "result": "complete|part|not_yet",
        "criteria": [
          {
            "criterion": "task_fulfilment|organisation_coherence|vocabulary|grammar_punctuation|ideas_evidence|comprehension|inference|language_effect|other",
            "met": "yes|part|no",
            "evidence": "<quote from the response>",
            "interpretive": false,
            "uncertain": false
          }
        ],
        "support_level": "independent|nudge|scaffold|worked_step|worked_solution",
        "alignment_explanation": "<how this task addressed the objective and constraints>",
        "proposed_bloom": "analyse",
        "uncertain": false,
        "uncertainty_reason": null
      }
    ],
    "errors_observed": [
      {
        "item_id": "T1",
        "lo_code": "{{LO}}",
        "error_type": "<short label>",
        "description": "<what the student did>",
        "diagnosis_status": "observed|inferred|uncertain",
        "kind": "misconception|method|calculation|reading|writing|unsure"
      }
    ],
    "summary": {
      "practised": "",
      "strengths": "",
      "gaps": "",
      "next_step": "",
      "student_well": "<one or two kind sentences to the learner: what went well>",
      "student_next": "<one or two kind sentences to the learner: what to practise next>"
    },
    "uncertainty_notes": [],
    "vocabulary": [
      {
        "term": "<word>",
        "lo_code": "{{LO}}",
        "evidence": "<sentence the student wrote>",
        "status": "introduced|demonstrated"
      }
    ]
  },
  "SCI": {
    "workflow": "claude-s9/1",
    "report_schema": "s9-report/1",
    "session_ref": "{{REF}}",
    "subject": "SCI",
    "session_type": "{{TYPE}}",
    "model": "<model name/version or unknown>",
    "duration_minutes": null,
    "objectives_addressed": [
      "{{LO}}"
    ],
    "activities": [],
    "items": [
      {
        "item_id": "Q1",
        "lo_code": "{{LO}}",
        "origin": "ai_generated",
        "question_key": null,
        "question_text": "<exact question you asked>",
        "modelled_on": [
          "<example key>"
        ],
        "tutor_mark_scheme": "<your mark points>",
        "stretch": false,
        "purpose": "practice|assessment|diagnostic|retrieval|worked_example",
        "fresh": true,
        "unfamiliar_context": false,
        "student_response": "<verbatim>",
        "claim": "<student's claim>",
        "reasoning_evidence": "<reasoning/evidence used>",
        "method_elements": "<variables, fair test, etc. or null>",
        "units_correct": null,
        "result": "complete|part|not_yet",
        "criteria": [
          {
            "criterion": "knowledge|claim|reasoning|evidence_use|method_variables|data_interpretation|calculation|units|conclusion|other",
            "met": "yes|part|no",
            "evidence": "<quote>",
            "uncertain": false
          }
        ],
        "support_level": "independent|nudge|scaffold|worked_step|worked_solution",
        "marking_rationale": "<rubric point used>",
        "proposed_bloom": "understand",
        "uncertain": false,
        "uncertainty_reason": null
      }
    ],
    "errors_observed": [
      {
        "item_id": "Q1",
        "lo_code": "{{LO}}",
        "error_type": "<short label>",
        "description": "<what the student did>",
        "diagnosis_status": "observed|inferred|uncertain",
        "kind": "misconception|method|calculation|reading|writing|unsure"
      }
    ],
    "summary": {
      "practised": "",
      "strengths": "",
      "gaps": "",
      "next_step": "",
      "student_well": "<one or two kind sentences to the learner: what went well>",
      "student_next": "<one or two kind sentences to the learner: what to practise next>"
    },
    "uncertainty_notes": []
  }
};

/** An app older than 0.70.0 checks for marks, so it is still asked for them; it says nothing about its version. */
export function withMarks(example, subject) {
  const e = JSON.parse(JSON.stringify(example));
  for (const item of e.items) {
    delete item.result;
    if (subject === 'MATH') {
      Object.assign(item, { method_marks_awarded: 1, method_marks_available: 1, answer_marks_awarded: 1, answer_marks_available: 1 });
    }
    for (const c of item.criteria || []) {
      delete c.met;
      Object.assign(c, subject === 'ENG' ? { marks_awarded: 2, marks_available: 3 } : { marks_awarded: 1, marks_available: 2 });
    }
  }
  return e;
}
