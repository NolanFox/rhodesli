# What the desk asks about an inscription

The desk used to ask “What occasion did the writer mean” after Qwen classified a retired captain's rank as an event. Matching the quotation character for character verified the transcription but supplied no evidence of an occasion. New drafts ask what the wording could refer to and which source could help check it. A single recognizable date on its own transcription line can prompt a conditional date question.

## The four museum readings

We replayed the four saved raw Qwen responses from the earlier Carnavalet trial through the quote filter, proposal writer and rendered desk. We used temporary review records and generated solid-color scans. The French comes from the museum catalog. [PH4998 museum record](https://www.parismuseescollections.paris.fr/en/node/152245) · [Original trial](2026-12-01-private-photo-research.md)

| Catalog passage | What the curator sees |
| --- | --- |
| Mounted verso, rank | “What might ‘Louis Barnet Capitaine en retraite’ refer to? Which other source could help you check?” |
| Recto, sitter | No question. |
| Recto, left inscription | One open question quotes the passage ending in “à Neuilly.” A second asks “If ‘1888’ is a date, what might it refer to here?” The evidence card retains its entire quoted passage. |
| Verso, uncertain lettering | No question. |

All three new questions remained pending and linked to the digest and accepted transcription revision. Replaying each response a second time added zero duplicates. A previously reviewed rejection in the fixture retained its original wording, version and decision. The desk versions newly generated questions separately.

## Independent controls

Three fresh offline calls used exact English poster text already recorded in the Library of Congress fixture. The model and extraction prompt were held fixed.

| Wording | Result |
| --- | --- |
| “Save a loaf a week - help win the war” | Qwen returned two event labels. Both quotations survived, including “help win the war,” which a curator can follow without assuming the source names a particular war. [Poster record](https://www.loc.gov/item/2002708923/) |
| “Will you help the women of France?” | Qwen called the appeal an event. Its open question retains the named country without asserting an occasion. [Poster record](https://www.loc.gov/item/94510050/) |
| “Victory Liberty Loan” | Qwen returned zero clues for this cataloged reference. The desk had no question to display. [Poster record](https://www.loc.gov/item/2002712328/) |

A constructed ambiguity control supplied “May” in all three categories. The curator saw one open question. These checks establish how the desk handles the supplied excerpts. Whether the campaign, place or date describes a photograph still requires a reader to investigate.

## A curator can ask about wording the model missed

Open an accepted transcription and choose **Ask about this wording**. Keep the full quotation or select a literal excerpt, enter the question and your name, and save. The question carries the same scan, original checksum, locator and accepted transcription revision. Its **Source reference** returns to that reading. Correcting the inscription marks the earlier question stale. Accepting a question keeps it out of factual caption and search choices.

A phone-width Chromium run imported the held Library of Congress *Victory Liberty Loan* poster, opened its reviewed lower slogan, saved a human question, reloaded the desk and followed the source link back to the exact reading. No text model was invoked. The earlier manual form had retained the source image and quote but could not bind the question to the reviewed revision. The route regressions also checked repeated submissions, a wrong locator, and a correction made after the question form was opened. [Poster](https://www.loc.gov/item/2002712328/) · [Browser replay](../../tests/e2e/test_curator_historical_ocr_browser.py)
