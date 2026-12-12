# Screening for visible print borders

A potential review question is whether tracing a pale straight border on all four sides finds more visibly bordered prints than inspecting bright edges or choosing scans blindly. A pale margin alone cannot establish a photographic process, a date or the original size. Scanner padding, a mount, a page or digital framing can look similar.

We removed all 105 distinct images in the earlier back-search packet from its 321 eligible representatives. For the remaining 216 in one source, we verified the original byte digests and ran three review lists of 32.

- Edge geometry looks for a coherent transition along each outer margin. The weakest side and geometric mean both contribute.
- Brightness averages the outer 2.5% strips, giving each side equal weight.
- Blind review uses a fixed random draw without replacement from digest order.

Geometry and brightness shared 14 positions. Geometry and blind shared three, brightness and blind shared six, and two scans occurred in all lists. The union contained 75 scans. A separate execution matched all 432 scores and all 96 ordered positions. See [aggregate commitments](coverage.json).

These are feasibility counts. There were no reader judgments, no measured accuracy and no selection rule for historical use. A reader test would require a frozen definition of a visible border and an explicit category for ambiguous padding.
