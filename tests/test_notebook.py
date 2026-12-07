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
    assert p["say"] == "Look at the two sides you know. " + notebook.CUE and p["action"] == "new" and p["state"] == "open"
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
    assert p["say"] == "Yes, that is right. " + notebook.CUE and p["blocks"][0]["text"].startswith("What is")
    p = notebook.parse("What is 3 + 4?")
    assert p["say"] == notebook.CUE and p["blocks"] == [{"type": "question", "text": "What is 3 + 4?"}]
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
                        "scrutinise new findings. " + notebook.CUE)
    assert [b["type"] for b in p["blocks"]] == ["text", "text", "table", "question"]
    assert p["blocks"][1]["text"] == 'The scientist claimed: "This medicine is 100% effective."'
    assert notebook.parse('<say>Have a go.</say><notebook action="new">\n? 3 * 4 * 5\n</notebook>')["say"] == "Have a go."
    assert notebook.blocks("? 3 * 4 * 5")[0]["text"] == "3 * 4 * 5"
