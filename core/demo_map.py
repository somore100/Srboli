# core/demo_map.py - a small ready-made knowledge map for Learn. No Kivy here.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

TITLE = "Demo map: how AI works"


def _lesson(title, intro, items, *requires):
    return {"title": title, "intro": intro, "items": items, "requires": list(requires)}


def _tf(q, answer, explain):
    return {"type": "tf", "q": q, "answer": answer, "explain": explain}


def _pick(q, options, answer, explain):
    return {"type": "choice", "q": q, "options": options, "answer": answer, "explain": explain}


INTRO, CHANCE = "Introduction to AI", "What is a probability?"

COURSE = {
    "title": TITLE, "topic": "How AI language models work", "level": "beginner", "mode": "map",
    "description": "Finish a lesson to unlock the ones connected to it.",
    "units": [
        {"title": "AI", "lessons": [
            _lesson(INTRO,
                    "- AI is software that does tasks we link with thinking.\n"
                    "- Today's AI mostly learns from examples instead of following written rules.",
                    [_pick("How does most modern AI learn?",
                           ["From examples", "From rules typed one by one", "It cannot learn"], 0,
                           "It adjusts itself to fit many examples. Nobody writes each rule."),
                     _tf("A spam filter trained on example emails is a kind of AI.", True,
                         "It learned what spam looks like from examples.")]),
            _lesson("Vectors",
                    "- A vector is a list of numbers.\n"
                    "- Models store the meaning of a word as a vector.\n"
                    "- Words used in similar ways get similar vectors.",
                    [_pick("What is a vector here?", ["A list of numbers", "A picture", "A rule"], 0,
                           "Just numbers, often hundreds or thousands of them."),
                     _tf("'cat' and 'dog' likely have more similar vectors than 'cat' and 'taxes'.",
                         True, "They appear in similar sentences.")],
                    INTRO),
            _lesson("Token prediction",
                    "- Text is cut into tokens: words or pieces of words.\n"
                    "- A language model guesses which token comes next.\n"
                    "- It gives every possible token a probability.",
                    [_pick("What does a language model predict?",
                           ["The next token", "The whole book at once", "The reader's mood"], 0,
                           "It adds one token, then predicts again."),
                     _tf("A token is always a whole word.", False,
                         "Long or rare words are often split into pieces.")],
                    INTRO, CHANCE),
            _lesson("Transformers",
                    "- A transformer is the network design behind most language models.\n"
                    "- Its attention step lets each token look at other tokens for context.",
                    [_pick("What does attention do?",
                           ["Links a token to the context around it", "Saves battery",
                            "Deletes rare words"], 0,
                           "That is how 'it' can be tied to the thing it refers to."),
                     _tf("Attention works on vectors.", True,
                         "Each token is a vector, and attention mixes them.")],
                    "Vectors"),
            _lesson("How a chatbot answers",
                    "- A chatbot runs a transformer that predicts one token at a time.\n"
                    "- Each new token is added to the text, and the model predicts again.",
                    [{"type": "order", "q": "Put one step of answering in order",
                      "answer": ["read", "predict", "add", "repeat"],
                      "explain": "Read the text, predict a token, add it, go again."},
                     _tf("A likely next token is always a true one.", False,
                         "The model predicts what fits, which can still be wrong.")],
                    "Transformers", "Token prediction"),
        ]},
        {"title": "Maths", "lessons": [
            _lesson(CHANCE,
                    "- A probability says how likely something is, from 0 to 1.\n"
                    "- 0 means never, 1 means certain.",
                    [_pick("A fair coin lands heads with probability...", ["0.5", "1", "2"], 0,
                           "Two equally likely sides."),
                     _tf("A probability can be 1.5.", False, "It stays between 0 and 1.")]),
        ]},
    ],
}
