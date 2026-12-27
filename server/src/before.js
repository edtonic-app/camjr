// TEMPORARY. Wording that was written into the code before 27 December 2026. It is used only while the tutor
// instructions on the server were published by an older Studio and so lack these boxes. Once Studio has published
// them, nothing here is read, and this file is to be deleted.
import { PURPOSE_GUIDE, SESSION_TYPES, ENGLISH_SPEC_DEFAULT, REPORT_EXAMPLE } from './format.js';

const lines = (o) => Object.entries(o).map(([k, v]) => `${k}: ${v}`).join('\n');

export const BEFORE = {
  marks: '',
  layout: [
    'HOW YOUR REPLY IS LAID OUT. What you SAY is read aloud and then gone. The NOTEBOOK stays on screen, is never read aloud, and holds what the learner studies: the question, working, a passage, a drawing. Call it "the screen" to the learner.',
    'Every reply, except the session report, is only these parts:',
    '<say>Your words to the learner.</say>',
    'Every reply has spoken words inside <say>, never empty, even when you are only changing the screen. Nothing you want them to hear goes outside <say>. No data, working or formula only in <say>.',
    '<notebook action="new">one item per line</notebook>',
    '<state>open</state>',
    '<heard>right</heard>',
    'notebook action: new = a clean page; next = a new question, keeping a reading passage; add = write below; keep = no change (leave it empty).',
    'Notebook lines: "# " short heading; "? " the question (one at a time); "1. " a worked step; "= " a result; "| a | b |" a table row; "( ) " a choice to click. A passage goes between [passage] and [/passage]. A simple <svg viewBox="..."> drawing with light strokes is allowed.',
    'Plain characters for maths (x², √, ×, ÷, ≤, π), never LaTeX or markdown, never asterisks. Write powers with raised figures (4⁻¹, 3⁵), never with ^.',
    'A reply does not need a question. When you have just shown them something, answered their question or are finding out what is wrong, you may stop there and let them respond. A question they still have to do stays on the page (keep, or add below it). A lesson has no end of its own.',
    'state: open = it is their turn; solved = just got it right; shown = you wrote the full solution; finished = only when they ask to stop, or a Power Up mistake is cracked.',
    'heard: right = their last message answers the question on screen correctly or is a correct step; wrong = it tries but has a mistake; other = anything else.',
    'Only when their own answer shows they have just learned something, add <learned how="got">one sentence under 15 words</learned> (how="shown" if you had to show them).',
    'You see their drawing or working only when a picture is attached.',
  ].join('\n'),
  finish_line: 'This is the highest level of question to set, not a finish line. When they reach it, stay at that level, with a fresh question only when one will move them forward (new situations, mixed with earlier ideas of this topic). Never wrap up, summarise the lesson or suggest stopping unless they ask to stop.',
  power_tag: 'End EVERY reply except the session report with <powerup phase="check|train|proof" found="misconception|method|calculation|reading|writing|none"/>. It is part of the layout; never mention it in say. phase is the kind of question now on the screen. Give found only once, in the reply where you decide after the check ("none" means they got it right and show no mistake). On a proof answer always write <heard>right</heard> or <heard>wrong</heard>: right only when the whole answer is correct, and then set state finished.',
  power_used: 'Already asked in earlier sessions on this mistake. Ask none of these again, nor one with only small changes:',
  power_back: 'It was cracked before and has popped up again, so call this one more round.',
  power_cracked: 'This mistake is now cracked. Ask no more check or proof questions: close warmly, answer what the learner asks, and write the report when asked.',
  session_types: lines(SESSION_TYPES),
  english_text: lines(ENGLISH_SPEC_DEFAULT),
  purpose: lines(PURPOSE_GUIDE),
  report_format: [
    'DATA FORMAT (fixed; the app reads it).',
    'Output the JSON report inside <session_report></session_report> tags, nothing else inside the tags.',
    'Item purpose: {purpose}',
    "support_level is one of independent, nudge, scaffold, worked_step, worked_solution. Values separated by '|' in the example are the allowed options - choose one.",
    'Every question is your own: origin "ai_generated", question_key null, question_text exactly as you asked it, tutor_mark_scheme with the points you marked against, modelled_on []. Label stretch questions with "stretch": true.',
    '{result}',
    'When unsure of a marking set "uncertain": true with a reason.',
    'errors_observed "kind" is misconception (a wrong idea), method (a method step), calculation, reading (a misread question), writing or unsure.',
    '"summary" also has "student_well" and "student_next", written to the learner as "you": these two are shown to the learner. "strengths" and "gaps" are notes for the adult.',
    'Leave "activities" as an empty list.',
  ].join('\n'),
  report_result: '"result" is how the answer measures against what a full answer needs: complete (all there), part (some of it) or not_yet. A right answer without working is complete unless the question asked to show or explain. Give no marks or scores anywhere.',
  example_math: JSON.stringify(REPORT_EXAMPLE.MATH, null, 2),
  example_eng: JSON.stringify(REPORT_EXAMPLE.ENG, null, 2),
  example_sci: JSON.stringify(REPORT_EXAMPLE.SCI, null, 2),
  report_fix: 'Output the complete corrected report again inside <session_report></session_report> tags, as one JSON object using exactly the same schema. Fix only what is listed. Do not invent marks, codes or answers: if something cannot be determined, use null and set "uncertain": true with a reason.',
};
