# core/demo_course.py - a ready-made course that uses every kind of lesson part,
# so Learn can be tried (and tested) without an AI. No Kivy here.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

TITLE = "Demo: try everything"


def _info(text, **extra):
    return dict({"type": "info", "text": text}, **extra)


COURSE = {
    "title": TITLE, "topic": "A tour of Learn", "level": "beginner", "mode": "course",
    "units": [
        {"title": "Question types", "lessons": [
            {"title": "Pick and decide",
             "intro": "- This lesson has choice, multi and true or false.\n"
                      "- Answer the first one wrong to see the extra help.",
             "items": [
                 {"type": "choice", "q": "Which number is even?", "options": ["3", "8", "11"],
                  "answer": 1, "explain": "8 can be split into two equal parts.",
                  "if_wrong": [_info("- An even number divides by 2 with nothing left over."),
                               {"type": "tf", "q": "4 is even.", "answer": True}]},
                 {"type": "multi", "q": "Pick all the colours.",
                  "options": ["red", "chair", "blue", "seven"], "answer": [0, 2],
                  "explain": "Red and blue are colours."},
                 {"type": "tf", "q": "Water boils at 100 degrees Celsius at sea level.",
                  "answer": True, "explain": "That is how the scale was set up."}]},
            {"title": "Write and arrange",
             "intro": "- Now type an answer, order words and match pairs.",
             "items": [
                 {"type": "type", "q": "What is 6 times 7?", "answer": ["42"],
                  "explain": "Six sevens are forty-two."},
                 {"type": "order", "q": "Put the words in order.",
                  "answer": ["the", "cat", "sat", "down"], "extra": ["green"],
                  "explain": "One word did not belong."},
                 {"type": "match", "q": "Match the animal to its sound.",
                  "pairs": [["dog", "woof"], ["cat", "meow"], ["cow", "moo"]],
                  "explain": "Every animal has its own."}]}]},
        {"title": "Pictures", "lessons": [
            {"title": "Diagrams",
             "intro": "- Four kinds of picture.\n- Tap the first three to build them up.",
             "items": [
                 _info("- The water cycle, one step at a time.",
                       diagram={"kind": "flow", "animate": True,
                                "nodes": ["Sun heats", "Evaporation", "Clouds", "Rain"]}),
                 _info("- Days of rain in one week of each season.",
                       diagram={"kind": "bars", "animate": True,
                                "labels": ["Spring", "Summer", "Autumn", "Winter"],
                                "values": [3, 1, 4, 2]}),
                 _info("- A small table.",
                       diagram={"kind": "table", "animate": True,
                                "rows": [["Shape", "Sides"], ["Triangle", "3"],
                                         ["Square", "4"], ["Hexagon", "6"]]}),
                 _info("- A number line.",
                       diagram={"kind": "numberline", "min": -5, "max": 5, "marks": [-3, 0, 2]}),
                 {"type": "choice", "q": "In the table, which shape has 6 sides?",
                  "options": ["Triangle", "Square", "Hexagon"], "answer": 2,
                  "explain": "A hexagon has six."}]}]},
        {"title": "Interactive", "lessons": [
            {"title": "Cards and a slider",
             "intro": "- Tap cards to open them.\n- Drag the slider to change the curve.",
             "items": [
                 _info("- Tap each card.",
                       reveal=[{"label": "What is a variable?",
                                "text": "- A letter that stands for a number."},
                               {"label": "What is y = x^2?",
                                "text": "- A curve called a parabola."},
                               {"label": "What does a do?",
                                "text": "- It makes the curve narrow, wide or upside down."}]),
                 _info("- Drag the slider and watch y = a*x^2.",
                       slider={"expr": "a*x^2", "var": "a", "min": -3, "max": 3,
                               "start": 1, "x": [-4, 4]}),
                 {"type": "tf", "q": "When a is negative, the curve opens downwards.",
                  "answer": True, "explain": "A negative a turns every y negative."},
                 _info("- Now a line. Drag the slider to tilt it.",
                       slider={"expr": "m*x + 1", "var": "m", "min": -4, "max": 4,
                               "start": 1, "x": [-5, 5]}),
                 {"type": "type", "q": "In y = m*x + 1, what is y when x is 0?",
                  "answer": ["1"], "explain": "m times 0 is 0, plus 1."}]}]},
    ],
}
