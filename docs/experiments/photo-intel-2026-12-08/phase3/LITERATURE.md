# LITERATURE — primary sources, licenses and availability (phase 3 lead)

Access date for every source: 2026-12-08. Two delegated workers (Sonnet) collected the sources; their
full tables, with every URL, are in `work/lit/L1_detection_quality.md` and
`work/lit/L2_dating_ocr.md`. This file is the lead's synthesis.

Status words:
- **VERIFIED (raw)**: the lead re-opened the raw file or JSON through a fetch agent that returned the
  raw text (23:10 EST); quotes are verbatim fragments.
- **VERIFIED (worker)**: a worker opened the primary page; the fetch tool it used returns a
  summarized view, so wording may not be verbatim.
- **PARTLY / UNVERIFIED**: as stated per item. Nothing in this file is taken from a search snippet
  unless it says so.

## 1. Licenses that decide what can be used

| Component | Code license | Weights / data license | Source | Status |
|---|---|---|---|---|
| InsightFace SCRFD-10GF (the production detector, `buffalo_l` det_10g) and SCRFD-500MF (`buffalo_sc` det_500m) | "The code of InsightFace is released under the MIT License." "There is no limitation for both academic and commercial usage." | Training data "(and the models trained with these data) are available for non-commercial research purposes only." Auto- and manually downloaded models "follow the above license policy (which is for non-commercial research purposes only)." Python package README: "The pretrained models provided with this library are for non-commercial research only, whether downloaded automatically or manually." "Model licenses apply separately from the library's MIT license." 2025-11-24 update: for `buffalo_l` "please contact recognition-oss-pack@insightface.ai for licensing". | https://raw.githubusercontent.com/deepinsight/insightface/master/README.md ; https://raw.githubusercontent.com/deepinsight/insightface/master/python-package/README.md | **VERIFIED (raw)** |
| SCRFD detector README | no license statement on the page | n/a | https://raw.githubusercontent.com/deepinsight/insightface/master/detection/scrfd/README.md | **VERIFIED (raw)**: none stated there |
| OpenCV YuNet (`face_detection_yunet_2023mar.onnx`, used here as system Y) | "All files in this directory are licensed under MIT License." | same directory statement; file downloaded free, SHA-256 `8f2383e4...2552fa4`, 232,589 bytes, recorded in `work/downloads/yunet/PROVENANCE.txt` | https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/README.md | **VERIFIED (raw)**. Training-data terms (WIDER FACE) are not stated in the zoo README. |
| WIDER FACE (training data for both detectors) | n/a | CC BY-NC-ND 4.0 per the Hugging Face dataset card | https://huggingface.co/datasets/CUHK-CSE/wider_face | PARTLY: the creators' own page failed to load (certificate error), so the official terms are unverified |
| MediaPipe BlazeFace | Apache-2.0 | Apache-2.0 (model card) | google/mediapipe LICENSE; HF litert-community card | VERIFIED (worker). Not tested here. Card: face box at least 5% of the image side, fixed cap on faces: a poor fit for group photos. |
| YOLOv5-face / Ultralytics YOLO | GPL-3.0 (label only) / AGPL-3.0 | not stated | repo pages | PARTLY |
| CORAL date model code (`coral-pytorch`) | MIT, "Copyright (c) 2020-2022 Sebastian Raschka" | n/a | https://raw.githubusercontent.com/Raschka-research-group/coral-pytorch/main/LICENSE.txt | VERIFIED (worker) |
| pyiqa (BRISQUE/NIQE/CLIP-IQA/MUSIQ ports) | PolyForm Noncommercial 1.0.0 | upstream weights terms not checked | repo README / LICENSE | VERIFIED (worker). This is why BRISQUE/NIQE/CLIP-IQA are "untested" in RESULTS. |
| piq | Apache-2.0 | CLIP weights license not checked | repo LICENSE | VERIFIED (worker) |
| Tesseract 5 + tessdata_best | Apache-2.0 | Apache-2.0 | repo READMEs | VERIFIED (worker) |
| PaddleOCR | Apache-2.0 | no separate weights statement | repo LICENSE | VERIFIED code / weights UNVERIFIED |
| TrOCR-base-handwritten | n/a | MIT (model card tag), trained on IAM English lines | HF card | VERIFIED (worker) |
| Surya | Apache-2.0 | weights restricted: "research, personal use, and startups under $5M funding/revenue" | repo README | VERIFIED (worker) |
| Apple Vision text recognition (used here for E4) | OS framework, no weights distributed | terms not opened | Apple developer documentation JSON | PARTLY |

Consequence for the archive: the detector in production is free to *run* only for non-commercial
research under its publisher's stated terms. That is a licensing fact, not a performance one. The
one permissively licensed detector measured here (YuNet) recalls fewer faces (RESULTS 1.3).

## 2. Face detection on historical, small or degraded faces

- **SCRFD** — Guo, Deng, Lattas, Zafeiriou, "Sample and Computation Redistribution for Efficient
  Face Detection", arXiv:2105.04714. https://arxiv.org/abs/2105.04714. WIDER FACE validation AP
  (Easy/Medium/Hard, VGA, single scale) from the repository table: SCRFD_10G 95.16 / 93.87 / 83.05;
  SCRFD_500M 90.57 / 88.12 / 68.51. **VERIFIED (raw)** for the table. Venue not verified.
- **YuNet** — Wu, Peng, Yu, "YuNet: A tiny millisecond-level face detector", Machine Intelligence
  Research 20(5), 2023, DOI 10.1007/s11633-023-1423-y. Zoo README: "This model can detect faces of
  pixels between around 10x10 to 300x300 due to the training scheme." The same README gives two
  inconsistent AP sets (0.834/0.824/0.708 in the text; 0.8844/0.8656/0.7503 in the table).
  **VERIFIED (raw)**. In RESULTS 1.5 YuNet's misses include faces 96 px and wider in the original
  scan; whether the stated size ceiling is the cause was not tested (YuNet was run on images resized
  to a 640 px long side).
- **Archival Faces** — Vasko, Herout, Hradis, "Archival Faces: Detection of Faces in Digitized
  Historical Documents", ICDAR 2025 Workshops, arXiv:2504.00558. https://arxiv.org/abs/2504.00558.
  Off-the-shelf detectors on 19th-20th century newspaper and book scans: YOLOv5-Face-M mAP50:95 0.24
  (AP50 0.52), RetinaFace 0.20 (0.46), MTCNN 0.05 (0.14); fine-tuned YOLO11-L 0.54 (0.82). Recall is
  not reported; SCRFD and YuNet are not in the table. Dataset on Zenodo
  (https://zenodo.org/records/15077975), CC BY-NC 4.0. VERIFIED (worker). Halftone print, not
  photographic prints.
- **Finding Tiny Faces** — Hu, Ramanan, CVPR 2017, arXiv:1612.04402. Abstract only. PARTLY.
- No 2024-2026 open detector was verified to beat SCRFD-10GF on WIDER hard; the one opened
  (WeaveFace, arXiv:2610.05865) reports lower hard AP. VERIFIED (worker).
- **Gap:** no primary study was found that measures detector *recall* on scanned family
  photographs. RESULTS section 1 is, as far as this search went, the only such measurement, and it
  is small.

## 3. Image quality and face image quality

- BRISQUE (Mittal, Moorthy, Bovik, IEEE TIP 2012) and NIQE (Mittal, Soundararajan, Bovik, IEEE SPL
  2013): citations from memory, pages not readable. UNVERIFIED.
- CLIP-IQA — Wang, Chan, Loy, AAAI 2023, arXiv:2207.12396. Abstract opened; code license not opened.
  PARTLY. MUSIQ — Ke et al., ICCV 2021, arXiv:2108.05997; repository states no license. VERIFIED
  (worker).
- Face image quality methods all lean on a face-recognition network: SER-FIQ (arXiv:2003.09373,
  CC BY-NC-SA code, needs ArcFace), CR-FIQA (arXiv:2112.06592, CC BY-NC), MagFace (arXiv:2103.06627),
  SDD-FIQA (arXiv:2103.05977). VERIFIED (worker) for the dependence. **They are out of scope here**
  (no recognition models) and non-commercial where a license is stated.
- OFIQ, the ISO/IEC 29794-5 reference implementation: MIT code, model files licensed separately;
  whether any component uses recognition embeddings could not be established. PARTLY.
- Wan et al., "Bringing Old Photos Back to Life", CVPR 2020, arXiv:2004.09484: structured (scratch,
  dust) vs unstructured (noise, blur) degradation. VERIFIED (worker).
- **Gap:** no study validating a no-reference metric against human ratings on scanned historical
  photographs was found. RESULTS 2.1 is a first, small measurement.

## 4. Dating photographs from the image

- Mueller, Springstein, Ewerth, "When was this picture taken?", ECIR 2017 (DEW, Flickr 1930-1999):
  about 7.1-7.5 years MAE (numbers via Molina et al., arXiv:2106.05618, best retrieval MAE 7.48).
  VERIFIED (worker) for Molina; DEW paper PDF not opened.
- Ginosar et al., "A Century of Portraits", arXiv:1511.02575: yearbook portraits, median error 4
  years (women), 6 (men); dataset stated as MIT on the project page. VERIFIED (worker).
- Barancova, Wevers, van Noord, "Blind Dates", arXiv:2310.06633: zero-shot CLIP on grayscale Dutch
  press photos 1950-1999 is biased toward the past; MAE 15.8 zero-shot vs 6.65 fine-tuned comes from
  a secondary index page. PARTLY.
- Zhou et al., "Seeing Time", arXiv:2606.05702 (https://arxiv.org/abs/2606.05702): the paper exists
  and claims VLMs exploit "grayscale versus color" cues; photo subset 1952-2025, 1,028 images;
  average colour-vs-grayscale accuracy gap about 37 points as relayed by the fetch tool. VERIFIED
  (worker) for existence and claim; PARTLY for table values. This is the published analogue of the
  shortcut measured locally in RESULTS 3.2.
- Cao, Mirjalili, Raschka, CORAL, arXiv:1901.07884: guarantees rank-consistent outputs, not
  calibrated intervals. VERIFIED (worker).
- Angelopoulos and Bates, arXiv:2107.07511: split conformal coverage is at least 1-alpha and at most
  1-alpha+1/(n+1) under exchangeability; about 1,000 calibration points suggested. VERIFIED (worker).
  The archive has 0 agreed documentary gold years today (RESULTS 3.3), so conformal intervals are
  not attempted.
- **Gap:** no model or VLM benchmark on scanned 1880s-1990s family prints was found.

## 5. Documentary dating aids

- **NYPL Photographers' Identities Catalog.** https://pic.nypl.org. Entries re-opened by the lead as
  raw JSON: https://pic.nypl.org/constituents/413445.json ("Gus Studio", Photographer, "156
  Rivington Street", New York, 1925-1946, biography source "City or Business Directory", member of
  the Photographers' Association of America 1943-1946) and
  https://pic.nypl.org/constituents/354846.json ("Gustave Wittmayer", "American, 1889-1968"; studios
  129 Rivington 1916-1917, 312 Grand 1917, 156 Rivington 1925-1945, 158 Rivington 1946-1957; sources
  PAA Directory 1944-1945, US Census 1930, death records, military records, city or business
  directory). **VERIFIED (raw).** The bulk-data license (CC0 per a search snippet) is UNVERIFIED: the
  GitHub repository returned 404.
- Weaver and Long, "Chromogenic Characterization: A Study of Kodak Color Prints, 1942-2008", Topics
  in Photographic Preservation 13 (2009).
  https://resources.culturalheritage.org/pmgtopics/2009-volume-thirteen/13_13_Weaver.html. "The era of
  the color snapshot began in January 1942 when Kodak introduced Kodacolor"; "By 1960, color
  photography overtook black and white in the U.S. amateur photofinishing market." Kodak back stamps
  from 1942; text date backprints from the late 1970s. VERIFIED (worker). Use: a colour snapshot
  print has a 1942 floor, which is the documentary basis for flagging CORAL years before 1942 on
  rater-confirmed colour photos.
- Telephone exchange names as a dating clue (the "TW 4" exchange on one imprint): secondary web
  pages only. UNVERIFIED as a bound.

## 6. OCR and handwriting recognition for inscriptions

- Open VLM OCR with permissive model-card licenses (not tested here; stated in advance): Qwen3-VL-8B
  (Apache-2.0), olmOCR-2-7B (Apache-2.0), MiniCPM-V-4.5 (Apache-2.0, documented CPU path through
  llama.cpp), DeepSeek-OCR (MIT), dots.ocr (MIT), PaddleOCR-VL (Apache-2.0), GOT-OCR2.0
  (Apache-2.0), Florence-2 (MIT). PaliGemma 2 is gated under the Gemma terms; CHURRO-3B is
  qwen-research. VERIFIED (worker) from model cards; none run on this machine.
- CHURRO — Semnani et al., EMNLP 2025, arXiv:2509.19768: on historical handwriting, normalized
  Levenshtein similarity 70.1 for the specialist model, 63.6 for Gemini 2.5 Pro, 30-47 for other
  frontier VLMs. VERIFIED (worker), table partly read. Mostly pre-1900 documents.
- Crosilla, Klic, Colavizza, arXiv:2503.15195, and Vesalainen et al., arXiv:2602.14524: abstracts
  only. PARTLY.
- **Gap:** no primary study of OCR or HTR on photograph inscriptions, photographer imprints,
  blind-stamped text or date stamps was found. "None found" after three searches, not "none exist".

## 7. Could not verify (carried forward honestly)

Official WIDER FACE terms; root LICENSE file of insightface (404; MIT rests on the README sentence);
SCRFD venue; BRISQUE and NIQE publisher pages; CLIP-IQA, MagFace, SDD-FIQA, FaceQnet licenses; OFIQ
component list; Palermo, Hays, Efros (ECCV 2012) content; DEW dataset license name; exact "Seeing
Time" table values; NYPL PIC bulk-data license; Apple Vision terms; weights licenses for PaddleOCR,
docTR, EasyOCR, Kraken; any border-style dating guidance from a conservation source.
