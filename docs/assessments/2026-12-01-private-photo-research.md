# Working through a historical photo collection

The private Mac desk is usable from draft PR #15. The two local practice folders each contain a launcher and their own originals and review ledger. Open **Cleveland-Historical-Photographs** to organize and search sixteen museum photographs, or **Dumas-Museum-Portraits** to follow a person and inspect their source records. Enter the key shown by the launcher. These are local working copies. [Curator guide](../ops/private-curator-desk.md)

| Task | Observed in the rendered product | Scope |
| --- | --- | --- |
| Find a photo from partial clues | Four queries combining a title or place and a detail in a reviewed description returned zero expected images before and four single correct results after. Try **Savoy portable darkroom** or **Lorraine ceramic plates**. Search is visible on a phone. | Sixteen public historical museum photographs. Four deliberately chosen queries demonstrate this failure and repair. |
| Reorder an album | A six-photo album went from four saves to one. The replay took 17 to 6 modeled actions on desktop and 21 to 6 on phone. Two identical positions survived, and one Undo restored the prior positions. Returning from filing preserved the one-photo search. | Historical images, prepared ordering task. Human interpretation time was not measured. |
| Follow a person | From a confirmed scan, open **Photographs and family records** and follow a family member. Two separately accessioned Nadar prints led to Dumas père. The linked son had a separately catalogued portrait. Each scan retained its confirmation note and citation. The exact filtered scan reopened. | Three museum images, a generated two-person GEDCOM and local practice confirmations. Two prints reproduce the same pose. The route uses exact references and declared family relationships. [Cleveland](https://www.clevelandart.org/art/1983.198) · [Met](https://www.metmuseum.org/art/collection/search/283117) · [Carnavalet](https://www.parismuseescollections.paris.fr/en/node/152245) |
| Read difficult handwriting | The reader could inspect two ink lines, retain an uncertain terminal mark and reopen the exact pixel crop from the accepted evidence card. | An 1865 manuscript and independent Library of Congress volunteer transcription. [Source, limits and replay](2026-12-01-handwriting-workstation.md) |
| Collect replies | The phone inbox showed all three approved museum derivatives. Two fictional replies were accepted, one rejected and one explicitly added as caption evidence. The browser made zero offsite requests. A relative can reopen a saved reply or mark it as previously sent and write about additional photos. | Local browser and offline file workflows. The photographs are historical. The testimony and recipient are simulated. |

## Translation from an actual photograph

Four French excerpts from the museum transcription of the recto and verso of Carnavalet PH4998 were run locally through the previously pinned Qwen2.5-1.5B-Instruct model and llama.cpp. Before inference the trial listed checks for each excerpt, including rank, names, place, date and uncertain lettering. An independent reviewer compared the actual drafts to the French and the museum record. Each inference took roughly seven to eight seconds on this Mac. [Museum record](https://www.parismuseescollections.paris.fr/en/node/152245)

- The longer inscription preserved the name, status as retired captain, Neuilly, Legion of Honor, artists’ society and 1888. Abbreviations and line breaks still require review.
- The shorter version of the same rank came out as “Captain, on leave.” That changes the meaning. A human needs to correct it.
- The sitter label came back unchanged, so the ordinary desk workflow declines to save a translation.
- The damaged name lost an internal uncertainty marker. The translation validator now refuses that draft. It also checks that written numbers survive.

All four excerpts come from the same object. The museum’s transcription supplied the inputs. These results establish neither handwriting recognition nor a translation accuracy rate. The local research and release boundaries for the personal collections and legacy uploads remain in force. [Custody and provider checkpoint](2026-12-01-relaunch-continuation.md)
