"""Pip as a reporter, for talk.py: an example of adding a microphone to a finished character.

TALK_HOLD keeps a hand somewhere while its owner talks; the other hand does the gesturing. OFFER is how far that hand
reaches toward the partner while the partner speaks.
"""
import example_character as pip
from charkit import Vector

SKIN = pip.SKIN
MIC = (.112, .052, -.034)                       # right wrist, relative to its shoulder: the mic sits just below the mouth
TALK_HOLD = {"hand_r": MIC}
OFFER = {"hand_r": (.022, .070, .020)}          # reach toward the guest while the guest speaks


def build(faces, pixel=False):
    c = pip.build(faces, pixel)
    c.material("mic", "#2d3340", "#20252f")
    c.material("mesh", "#6d7788", "#566072")
    c.material("flag", "#e0552f", "#c24423")
    c.part("prop", "mic")
    hold = {"hand_r": MIC}
    m, h = c.in_pose(hold, "R_Hand"), c.joint_in(hold, "R_Hand")
    up = Vector((-.16, .02, 1)).normalized()
    at = lambda d: m @ (h + Vector((.012, .012, 0)) + up * d)
    c.tube("stick", [at(-.045), at(.0), at(.045)], [.0085, .0095, .011], "mic", "R_Hand", n=16)
    c.tube("cube", [at(.032), at(.036), at(.066), at(.070)], [.014, .021, .021, .014], "flag", "R_Hand", n=24)
    c.ball("mesh", at(.092), (.023, .023, .026), "mesh", "R_Hand", rot=m.to_3x3(), n=24)
    c.wear(bag="satchel")
    return c
