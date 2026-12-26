"""0.19.4 - reading the tutor's reply into the spoken line and the notebook."""
from app.premium import notebook

FIRST = """<say>Look at the **two** sides you know.</say>
<notebook action="new">
# Triangles
<svg viewBox="0 0 10 10">
<line x1="0" y1="0" x2="9" y2="9"/>
</svg>
? Find x.
| a | b |
|---|---|
| 6 | 8 |
( ) 10
( ) 14
</notebook>
<state>open</state>"""


def a(text):
    return {"role": "assistant", "content": text}


def test_the_three_parts():
    p = notebook.parse(FIRST)
    assert p["say"] == "Look at the two sides you know." and p["action"] == "new" and p["state"] == "open"
    assert [b["type"] for b in p["blocks"]] == ["title", "diagram", "question", "table", "choices"]
    assert p["blocks"][3]["rows"] == [["a", "b"], ["6", "8"]] and p["blocks"][4]["options"] == ["10", "14"]


def test_keep_add_and_next():
    passage = a('<say>Read.</say><notebook action="new">\n[passage]\n1 The gate.\n2 The moss.\n[/passage]\n? One?\n'
                '</notebook><state>open</state>')
    s = notebook.screen([passage])
    assert s["board"][0] == {"type": "passage", "lines": ["The gate.", "The moss."]}
    s = notebook.screen([passage, a("<say>Not yet.</say><notebook action=\"keep\"></notebook><state>open</state>")])
    assert len(s["board"]) == 2 and s["say"] == "Not yet." and s["turns"] == 2
    s = notebook.screen([passage, a('<say>Yes.</say><notebook action="add">\n= Moss\n</notebook><state>solved</state>')])
    assert [b["type"] for b in s["board"]] == ["passage", "question", "result"] and s["fresh"] == 2 and s["state"] == "solved"
    s = notebook.screen([passage, a('<say>Next.</say><notebook action="next">\n? Two?\n</notebook><state>open</state>')])
    assert [b["type"] for b in s["board"]] == ["passage", "question"] and s["board"][1]["text"] == "Two?"


def test_replies_that_ignore_the_format_still_reach_the_learner():
    p = notebook.parse("Yes, that is right.\n---\nWhat is the Sun-centred model called?")
    assert p["say"] == "Yes, that is right." and p["blocks"][0]["text"].startswith("What is")
    p = notebook.parse("What is 3 + 4?")
    assert p["say"] == "" and p["blocks"] == [{"type": "question", "text": "What is 3 + 4?"}]
    p = notebook.parse("<say>Here it is.</say>\nSolve 3x = 21")
    assert p["say"] == "Here it is." and p["blocks"][0]["text"] == "Solve 3x = 21" and p["action"] == "add"
    p = notebook.parse('<say>Cut off</say><notebook action="new">\n? Half a quest')
    assert p["blocks"][0]["text"] == "Half a quest"


def test_the_report_is_never_shown_and_the_end_is_noticed():
    done = a('<say>That is the lesson.</say><notebook action="keep"></notebook><state>finished</state>')
    s = notebook.screen([a(FIRST), done, a("<session_report>{}</session_report>")])
    assert s["finished"] and s["state"] == "finished" and s["say"] == "That is the lesson." and s["turns"] == 2
    assert "session_report" not in notebook.as_text("Well done.\n<session_report>{}</session_report>")


def test_maths_is_not_mistaken_for_marks():
    p = notebook.parse('<notebook action="new">\n|x| = 5\n2**3 and 4**2\n</notebook>')
    assert [b["text"] for b in p["blocks"]] == ["|x| = 5", "2**3 and 4**2"]


def test_talk_leaves_the_notebook_and_is_spoken():
    """The reply seen on the learner's computer (0.19.4): lead-in, activity heading and question without a mark."""
    p = notebook.parse("""<say>Exactly right! It disproved the geocentric model [2 marks].</say>
<notebook action="new">
# Activity 3: Data, diagram or table
Now, let's look at how scientists scrutinise new findings.
A scientist in 1850 tested a new medicine on 10 sick patients.
The scientist claimed: *"This medicine is 100% effective."*
| Patients | Follow-up |
| 10 | None |
Why did others reject the claim? Give two reasons. [2 marks]
</notebook><state>open</state>""")
    assert p["say"] == ("Exactly right! It disproved the geocentric model. Now, let's look at how scientists "
                        "scrutinise new findings.")
    assert [b["type"] for b in p["blocks"]] == ["text", "text", "table", "question"]
    assert p["blocks"][1]["text"] == 'The scientist claimed: "This medicine is 100% effective."'
    assert notebook.parse('<say>Have a go.</say><notebook action="new">\n? 3 * 4 * 5\n</notebook>')["say"] == "Have a go."
    assert notebook.blocks("? 3 * 4 * 5")[0]["text"] == "3 * 4 * 5"


def test_the_learning_board_fills_with_or_without_the_tutor_writing_it():
    q = a('<say>Try.</say><notebook action="new">\n? Find x.\n</notebook><state>open</state>')
    shown = a('<say>Here.</say><notebook action="add">\n= 12\n</notebook><state>shown</state>')
    s = notebook.screen([q, {"role": "user", "content": "no idea"}, shown])
    assert s["learned"] == [{"how": "shown", "text": "Find x."}] and s["page"] == 1
    assert [b["type"] for b in s["board"]] == ["question", "answer", "result"] and s["board"][1]["text"] == "no idea"
    turned = notebook.screen([q, {"role": "user", "content": "12"}, a('<say>Next.</say><notebook action="next">\n? Two?\n</notebook>')])
    assert turned["earlier"][0]["label"] == "Find x." and turned["earlier"][0]["blocks"][1] == {"type": "answer", "text": "12"}
    line = a('<say>Yes.</say><notebook action="keep"></notebook><state>solved</state>\n'
             '<learned how="got">Subtract the squares.</learned>')
    s = notebook.screen([q, {"role": "user", "content": "12"}, line])
    assert s["learned"] == [{"how": "got", "text": "Subtract the squares."}]
    assert "Subtract" not in notebook.as_text(line["content"]) and "Subtract" not in str(s["board"])


def test_nothing_is_learned_before_the_learner_has_answered():
    q = a('<say>Try.</say><notebook action="new">\n? Find x.\n</notebook><state>open</state>')
    # the tutor writes a learned line in the reply that only sets the next question
    setup = a('<say>Now look.</say><notebook action="next">\n? Why did the model change?\n</notebook><state>open</state>\n'
              '<learned how="got">The nuclear model improves on the solid sphere.</learned>')
    for between in ([], [{"role": "user", "content": "Next, please."}], [{"role": "user", "content": "Give me a different question."}]):
        assert notebook.screen([q, *between, setup])["learned"] == []
    # a reply that is first on the screen, with no learner words at all
    assert notebook.screen([setup])["learned"] == []
    # the fallback names the question that was answered, not the new one the same reply sets
    solved_and_next = a('<say>Yes.</say><notebook action="next">\n? Why did the model change?\n</notebook><state>solved</state>')
    s = notebook.screen([q, {"role": "user", "content": "12"}, solved_and_next])
    assert s["learned"] == [{"how": "got", "text": "Find x."}]


def test_handwriting_is_grouped_into_lines():
    from app.ui import ink
    top_right, top_left, below = [[80, 10], [90, 30]], [[10, 12], [20, 28]], [[10, 60], [20, 80]]
    assert ink.lines([below, top_right, top_left]) == [[top_left, top_right], [below]]
    try:
        ink.recognise([top_left])
    except ink.InkError as exc:
        assert str(exc)                          # no recogniser here: a plain sentence, never a crash


def test_a_dropped_question_is_not_written_in_the_notebook():
    first = '<say>Look.</say><notebook action="new">? Why is the sky blue?</notebook><state>open</state>'
    second = '<say>Fair point.</say><notebook action="next">? What colour is it at dusk?</notebook><state>open</state>'
    s = notebook.screen([{"role": "assistant", "content": first},
                         {"role": "user", "content": "Give me a different question."},
                         {"role": "assistant", "content": second}])
    assert [b["type"] for b in s["board"]] == ["question"]
    assert not any(b["type"] == "answer" for p in s["earlier"] for b in p["blocks"])


# ------------------------------------------------------------------ 0.32.6: attempts, "You said", and going round in circles
def u(text):
    return {"role": "user", "content": text}


ASKED = a('<say>Try this.</say><notebook action="new">\n? What is a theme?\n</notebook><state>open</state>'
          '<heard>attempt</heard>')
KEPT = a('<say>Nearly.</say><notebook action="keep"></notebook><state>open</state><heard>attempt</heard>')
EASIER = a('<say>Fair.</say><notebook action="next">\n? Which one is an idea?\n</notebook><state>open</state>'
           '<heard>other</heard>')


def test_the_heard_part_is_read_and_never_reaches_the_screen():
    p = notebook.parse('<say>Hi.</say><notebook action="new">\n? One?\n</notebook><state>open</state>'
                       '<heard>attempt</heard>')
    assert p["heard"] == "attempt" and [b["type"] for b in p["blocks"]] == ["question"] and "heard" not in p["say"]
    for text in ('<say>Hi.</say><notebook action="new">\n? One?\n<heard>other</heard>\n</notebook><state>open</state>',
                 '<say>Hi.</say><notebook action="new">\n? One?\n</notebook><state>open</state>\n<heard>other'):
        q = notebook.parse(text)
        assert q["heard"] == "other" and [b["type"] for b in q["blocks"]] == ["question"], text
    assert notebook.parse("<say>Hi.</say><state>open</state>")["heard"] is None        # an older reply: nothing changes


def test_a_message_that_is_not_an_attempt_is_kept_as_you_said_and_nothing_is_learned_from_it():
    complaint = u("how would i know, you have not taught me")
    s = notebook.screen([ASKED, complaint, EASIER])
    assert s["earlier"][0]["blocks"][-1] == {"type": "said", "text": complaint["content"]}
    assert [b["type"] for b in s["board"]] == ["question"] and s["board"][0]["text"] == "Which one is an idea?"
    assert s["learned"] == []
    # a wrong or guessing try is still an answer; so is any reply that does not say
    s = notebook.screen([ASKED, u("a big idea"), KEPT])
    assert s["board"][-1] == {"type": "answer", "text": "a big idea"}
    plain = a('<say>Nearly.</say><notebook action="keep"></notebook><state>open</state>')
    assert notebook.screen([ASKED, u("a big idea"), plain])["board"][-1]["type"] == "answer"


def test_the_tries_on_one_question_are_counted_and_start_again_with_a_new_question():
    assert notebook.screen([ASKED])["tries"] == 0
    assert notebook.screen([ASKED, u("one")])["tries"] == 1
    assert notebook.screen([ASKED, u("one"), KEPT, u("two")])["tries"] == 2
    assert notebook.screen([ASKED, u("one"), KEPT, u("two"), EASIER])["tries"] == 0          # a new question
    solved = a('<say>Yes.</say><notebook action="add">\n= A big idea\n</notebook><state>solved</state>')
    assert notebook.screen([ASKED, u("one"), KEPT, u("two"), solved])["tries"] == 0
    # the opening line, before anything is on the screen, is not a try
    assert notebook.screen([u("Hello, I am ready to start."), ASKED])["tries"] == 0


def test_tries_after_counts_the_message_about_to_be_sent_but_not_the_apps_own_buttons():
    chat = [u("Hello, I am ready to start."), ASKED, u("one"), KEPT]
    assert notebook.tries_after(chat, "two") == 2 and notebook.tries_after(chat[:2], "one") == 1
    for button in notebook.COMMANDS:
        assert notebook.tries_after(chat, button) == 0


def test_the_answer_on_the_page_is_marked_only_when_it_is_certain():
    """0.38.0: right and not yet; a reply that moves on without saying marks nothing."""
    q = '<say>Try it.</say><notebook action="new">? What is 3/4 + 1/8?</notebook><state>open</state>'
    def after(reply, answer="4/12"):
        board = notebook.screen([{"role": "assistant", "content": q}, {"role": "user", "content": answer},
                                 {"role": "assistant", "content": reply}])
        blocks = board["board"] + [b for p in board["earlier"] for b in p["blocks"]]
        return [b.get("right") for b in blocks if b["type"] == "answer"]
    assert after('<say>No.</say><notebook action="keep"></notebook><state>open</state><heard>wrong</heard>') == [False]
    assert after('<say>Yes.</say><notebook action="keep"></notebook><state>solved</state>', "7/8") == [True]
    assert after('<say>Harder.</say><notebook action="next">? Now 5/6 + 1/12?</notebook><state>open</state><heard>right</heard>') == [True]
    assert after('<say>Look.</say><notebook action="keep"></notebook><state>open</state><heard>attempt</heard>') == [None]    # an older server does not say, so nothing is marked
    assert after('<say>Here.</say><notebook action="next">? 3/4 = __/8</notebook><state>open</state><heard>attempt</heard>') == [None]


def test_the_hint_and_dont_know_buttons_are_not_answers():
    assert not notebook.is_answer(notebook.HINT) and not notebook.is_answer(notebook.DUNNO)


def test_a_second_copy_of_the_spoken_words_is_not_put_on_the_page():
    words = "The long side faces the right angle, so it is the longest one here."
    p = notebook.parse(f'<say>{words}</say>\n{words}\n<notebook action="add">= 10 cm</notebook><state>shown</state>')
    assert p["say"] == words and [b["type"] for b in p["blocks"]] == ["result"]
