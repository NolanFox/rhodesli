# Literature scan 2025 to Dec 2026 for Rhodesli (detection, cross-age, degradation, FIQA, dating/OCR)
Scan date 2026-12-08. Budget used: 29 web searches, 19 fetches. Tags: FETCHED = abstract or body page opened; SNIPPET-ONLY = seen only in search result text. Numbers are aggregate benchmark results quoted from the pages, never recomputed.
Prior work read first: FABLE_RESEARCH.md (cites 2204.01760, 2301.05776, AdaFace/CVLFace, KP-RPE 2403.14852, Archival Faces 2504.00558, XQLFW, CR-FIQA, ViT-FIQA 2508.13957, 2308.07967, CodeFormer++ 2510.04410, CHURRO 2509.19768, 2602.14524, Blind Dates 2310.06633, TIME10k 2510.19559, ArtFace 2508.20626, LVFace 2501.13420); RESULTS section 8 (rejected: quality-weighted prototypes, S-norm, AdaFace swap, genderage for ages; inconclusive: flip-TTA, k-reciprocal, AdaFace on synthetic low-res/JPEG; untested: KP-RPE, detector multi-scale recall); year_estimation.md (cites Paplham 2511.05464, DEW 2017, MyHeritage PhotoDater).

Tool caveat: WebFetch returns a small-model summary, and several PDFs/pages failed (AAAI page denied by bot wall, Idiap IJCB PDF unreadable, WACV page 403). Items depending on those are SNIPPET-ONLY.

## A. Face DETECTION on historical/degraded photos

A1. Archival Faces: Detection of Faces in Digitized Historical Documents. Vasko, Herout, Hradis. ICDAR 2025 Workshops (GREC), arXiv 2504.00558. FETCHED (html v2).
- Shows: 2.2k newspaper/book images, 11k boxes. Box mAP@50:95: YOLOv5-Face(M) 0.24, RetinaFace 0.20, YOLO11-L on WIDER only 0.22; YOLO11-L WIDER+Archival (10-fold CV) 0.54, YOLOv8-L 0.53. Training-size effect: ~538 images 0.47, ~1,103 0.52, ~1,985 0.54. DETR 0.05, CoDETR 0.08. Quote: "fine-tuned models reach up to 125% higher box mAP than the best generic detector."
- Code/weights: dataset on Zenodo (doi 10.5281/zenodo.15077975); fine-tuned weights/code not mentioned; dataset license not stated on the page. YOLO11-L is CPU-runnable but slow; YOLO-n/s variants fine.
- New vs FABLE: already covered (cited, snippet) but this adds the exact table, the 538-image data-efficiency curve and the finding that SCRFD was not among the compared pretrained detectors (RetinaFace and YOLOv5-Face were).
- Experiment (detection-only, non-biometric): the domain is halftone newsprint, not photographic prints, so do NOT expect 24% mAP in Rhodesli. Run the cheap probe from FABLE E5 (SCRFD multi-scale + 2x upsample, union, audit ~30 photos). If recall gaps exist, the 538-image curve says ~500 owner-box-corrected Rhodesli faces could fine-tune a small YOLO-face; a CPU fine-tune is slow, so treat as stretch.

A2. The Impact of Image Resolution on Face Detection: MTCNN, YOLOv11, YOLOv12. arXiv 2507.23341 (Jul 2025). FETCHED abstract.
- Shows: resolutions 160, 320, 640; qualitative only on the page: YOLOv11 more accurate than YOLOv12 and MTCNN (gap larger at high resolution), YOLOv12 slightly better recall, MTCNN slow. No SCRFD. No numbers retrieved.
- Code: not checked. New vs FABLE: new but low value (does not include SCRFD, no historical data).
- Experiment: none beyond the upsample probe in A1.

A3. SFE-DETR: Enhanced Transformer-Based Face Detector for Small Target Faces. Yang, Jiang, Song. Sensors 26(1):125, published 2025-12-24. SNIPPET-ONLY (search result text).
- Shows: WIDER FACE Hard 86.3%; 28.1% fewer params than RT-DETR-R18; SCUT-HEAD mAP50 94.7%.
- Code: none seen. RT-DETR-R18 scale is borderline for CPU. New vs FABLE: new; not testable without released weights.

A4. VintageFace (SSDiff), Self-Supervised Selective-Guided Diffusion for Old-Photo Face Restoration. NeurIPS 2025, arXiv 2510.12114. SNIPPET-ONLY.
- Shows: 300 real old face photos in three degradation levels (100 each); identity assessed with CLIP identity distance and qualitative views, not a face-recognition verification rate. Code: github.com/PRIS-CV/SSDiff (named in snippet, not opened).
- New vs FABLE: new. Useful as a degradation-tiered real old-photo set for a DETECTION-recall test, but the data link was not verified. Do not use restoration output as recognition input (AD-037 stands).

Queries with no further 2025-2026 yield for detection: "face detection historical photographs degraded old photos benchmark 2025", "small face detection tiny faces group photos 2025 SCRFD comparison", "face detector 2026 robust degraded blurred low-light small faces". No 2026 arXiv paper on detection for degraded historical PHOTOGRAPHS (as opposed to newspaper scans) was found. No SCRFD successor found.

## B. Cross-AGE and child-to-adult robustness (published aggregates only; recognition experiments not planned)

B1. AQUAFace: Age-Invariant Quality Adaptive Face Recognition for Selfie vs ID Verification. Agarwal et al. AAAI 2025, pp. 1719-1727. SNIPPET-ONLY (page bot-walled).
- Shows: claims state of the art on CALFW, CPLFW, CFP-FP, AgeDB, IJB-C, TinyFace; adaptive-margin loss from an age x quality likelihood ratio on top of ArcFace. Scores not retrieved. Training-time method; project page sadiqebrahim.github.io/AQUAFace (code not confirmed).
- New vs FABLE: new, but training-time only (FABLE already says no test-time cross-age method exists).

B2. From Age Estimation to Age-Invariant Face Recognition (OrdCon). Wang, Sanchez, Li, Clarke. IEEE TIFS vol 20, 2025, pp. 8525-8540 (arXiv 2501.01760). SNIPPET-ONLY.
- Shows: cross-dataset age-estimation MAE lower by ~1.38 on average, AIFR accuracy +1.87% on average; homogeneous-dataset results "comparable" to SOTA. Training-time. New vs FABLE: new, not actionable.

B3. Age-Defying Face Recognition with Transformer-Enhanced Loss. arXiv 2412.02198 (Dec 2024, v4 later). SNIPPET-ONLY. Claims SOTA on CALFW/AgeDB. Training-time. Outside window by date.

B4. DArFace: Deformation Aware Robustness for Low Quality Face Recognition. Gulshad, Aldahlawi. arXiv 2505.08423 (May 2025, v4 Oct 2025). FETCHED abstract.
- Shows: adversarial global+local elastic deformation during training plus identity-consistency contrastive loss; claims gains on TinyFace, IJB-B, IJB-C; no numbers on the page; no code link. Training-time. New, not actionable.

B5. Idiap IJCB 2026 paper on synthetic low-resolution training data (file S.Luevano_IJCB2026_2026.pdf; title not extracted). SNIPPET-ONLY (PDF unreadable, search summary only).
- Shows (per search summary, unverified): models that rank well on artificially downsampled LFW/CFP-FP/AgeDB-30 do not keep their ranking on natively low-resolution TinyFace.
- New vs FABLE: new and methodologically important: RESULTS section 8 found AdaFace "inconclusive on synthetic low resolution"; this suggests synthetic downsampling is a poor predictor of real degraded-photo behavior, so real hand-audited slices matter more than synthetic degradation sweeps. Verify by opening the PDF before citing.

B6. Child cross-age: no 2025-2026 dataset or method found. Search returned only YFA (2204.01760), CLF, ECAF (child-adult verification, 6k pairs, from snippet; year not verified), YLFW (2301.05776). FABLE already covers the 2022 YFA numbers (ArcFace TAR@0.01% 92.8 at 6 months to 72.8 at 36 months). Queries: "face recognition children to adult longitudinal cross-age 2025 2026 dataset benchmark"; "age-invariant face recognition 2025 AgeDB CALFW state of the art".

B7. Synthetic aging augmentation: Synthetic Face Ageing (Yao et al.), arXiv 2406.06932, 2024 (outside window), FETCHED: TAR@FMR 1e-3 at a 40-year gap rose from 88.88% to 92.21% on B3FD with SAM-generated training data. Training-time, generator-based; shown only as context.

B8. Grayscale: "What's color got to do with it? Face recognition in grayscale", Bhatta et al., IEEE T-BIOM vol 7, 2025 (arXiv 2309.05180). SNIPPET-ONLY. Claim: matchers reach "essentially the same accuracy" on grayscale or color versions of test images. Relevant to sepia/B&W prints (colorization or sepia removal should not be a priority). New vs FABLE: new.
- Experiment (non-biometric version): none needed; informational. A recognition version (compare embeddings of desaturated vs sepia crops) is a recognition experiment; skip.

B9. Backbones (context, already in FABLE): LVFace ICCV 2025 (2501.13420) and KP-RPE are already covered. FRoundation (Fraunhofer, arXiv 2410.23831): foundation models underperform face-specific models (SNIPPET-ONLY, 2024). IJCB-AFMFR 2026 competition (alphaxiv 2607.24422): adapting CLIP ViT-L/14 with synthetic data, ranked by Borda over LFW, CFP-FP, AgeDB-30, CALFW, CPLFW, IJB-B/C, TinyFace (SNIPPET-ONLY). No new open-weight backbone beating AdaFace/KP-RPE/LVFace on TinyFace was found. Query: "face recognition foundation model 2026 open weights ONNX ...".

## C. DEGRADATION robustness and restoration as preprocessing

C1. No 2025-2026 study was found that runs face recognition on restored OLD or archival photos and reports verification rates. Searches: "old photograph face restoration identity preservation face recognition evaluation 2025 2026 ..."; "face recognition on restored low-quality images does restoration help identity verification 2025 2026 ...". This supports AD-037 (do not restore before recognition).
- Related: CodeFormer++ (2510.04410, covered), WaveFace (2403.12760, covered), 2507.07464 (Son and Kim, adverse-weather BFR; FETCHED abstract; no recognition numbers, no code), Farid CVPRW 2024 (12 enhancement methods, two deep FR systems; forensic cautions; 2024, outside window, SNIPPET-ONLY), 2308.07967 (2023, covered).
- New vs FABLE: confirms the gap; nothing new to test.

C2. Surveillance Facial Image Quality Assessment (SFIQA-Bench / SFIQA-Assessor). Jiang et al. arXiv 2602.07403 (Feb 2026). FETCHED abstract. 5,004 surveillance face images from 3 cameras, 6 rated quality dimensions (noise, sharpness, colorfulness, contrast, fidelity, overall), lightweight multi-task model with task tokens. No numbers, size or release statement on the page.
- New vs FABLE: new. Its quality dimensions (sharpness, contrast, noise) map onto print degradations, but release is unconfirmed.

C3. Real-image degradation sets: VintageFace (A4), NTIRE 2025 Real-World Face Restoration (arXiv 2504.14600; WebPhoto-Test with aging, fading; SNIPPET-ONLY). Usable as detection/quality test imagery, not recognition ground truth.

## D. Face/image QUALITY assessment

D1. Employing Vision-Language Models for Face Image Quality Assessment. Saritas, Onaran, Struc, Ekenel. arXiv 2605.17489 (17 May 2026). FETCHED abstract.
- Shows: zero-shot VLM FIQA benchmarked against traditional FIQA with error-versus-reject curves, from surveillance to synthetic images; "biometric utility depends more on architecture than parameter count"; scores vary with prompt; in a synthetic-degradation ablation larger VLMs were more internally consistent but detected degradations worse than smaller ones. Concludes VLM FIQA can complement conventional pipelines as an interpretability module. No numeric values on the page.
- Code: github.com/ThEnded32/VLM4FIQA (stated in abstract, not opened); VLM size drives CPU feasibility (small VLMs only).
- New vs FABLE: new (FABLE listed only ViT-FIQA/CR-FIQA/eDifFIQA/SER-FIQ, with no VLM FIQA).
- Experiment (non-biometric): on face crops from Rhodesli, score with (a) det_score x pixel size, (b) CR-FIQA(S), (c) a small VLM prompt ("is this face blurred / occluded / low-resolution"), then rank-correlate and check against owner-flagged "bad crop" examples; the deliverable is a crop-quality triage list and no identity labels are needed. RESULTS section 8 rejected quality-weighted PROTOTYPES, but this tests quality as a human-triage filter, not as a recognition weight.

D2. TransFIRA+: Transfer Learning for Biometric Recognizability Assessment. Tu, Narayan, Gleason, Xu, Meyn, Goldstein, Patel. arXiv 2611.23442 (Nov 2026). FETCHED abstract.
- Shows: recognizability predicted from class-center similarity (CCS) and angular separation (CCAS) in the embedding space of a pretrained encoder, no quality labels; on BRIAR face verification TAR@1e-6 FMR rises from 0.085 (uniform averaging) to 0.598 with CCS-predicted weighting. Project page transfira.github.io/plus (no repo confirmed).
- New vs FABLE: new. It is a recognition-side method needing identity labels to build CCS targets (Rhodesli has 116 confirmed identities), and is a form of quality weighted aggregation, which RESULTS section 8 rejected on this archive. Review only; low priority.

D3. ViT-FIQA. Atzori et al. (not verified), ICCVW 2025, arXiv 2508.13957. SNIPPET-ONLY here (FABLE: already covered). Learnable quality token plus regression head; evaluated on LFW, CALFW, AgeDB-30, Adience, XQLFW, CFP-FP, CPLFW; "consistently ranks among top-performing methods". No code link found. Already covered.

D4. VQualA 2025 FIQA Challenge, arXiv 2508.18445 (ICCV 2025 workshops). SNIPPET-ONLY. Perceptual quality of in-the-wild faces with efficient/mobile models. New vs FABLE: new; perceptual, not recognition-utility; challenge winners may have code (not checked).

D5. No new historical-photo-specific FIQA paper found. Query: "face image quality assessment 2025 new method CR-FIQA comparison arXiv"; "... 2026 unified quality score recognizability vision-language".

## E. PHOTO DATING and OCR of inscriptions

E1. Photo Dating by Facial Age Aggregation. Paplham, Franc. WACV 2026 pp. 8103-8112, arXiv 2511.05464. FETCHED (arXiv html); WACV page 403.
- Shows: capture year = known birth year + visually estimated age, probabilistic over several faces plus optional career priors; CSFD-1.6M (>1.6M faces, movie stills) with annotations/ArcFace embeddings/age posteriors released but not images. Quote: "surpasses it for all images containing two or more faces"; for single-face images the scene baseline is better. Scene baseline MAE 3.25 yr (a known identity present) and 5.35 yr (only unmatched faces). Age estimator "cvut_002" ViT-B/16 on proprietary data; ResNet-101 age MAE on AgeDB 5.25 (pretrained on CSFD-1.6M) vs 6.34 (IMDB-WIKI). Page says "Data and code will be published upon paper acceptance" (release status unchecked).
- Domain caution: movie stills, color-era; Rhodesli prints are older and often B&W.
- New vs FABLE/year_estimation.md: already covered; adds the stratified scene-baseline MAEs and the finding that single-face dating is worse than scene dating.
- Experiment (non-biometric via documented ages): on photos with owner-documented birth years and confirmed identities, compute birth_year + Gemini-estimated age and compare with the Gemini scene label. Uses stored outputs, no embeddings. This is the E6 apparent-age check in FABLE with a measured published reference.

E2. Out of the box age estimation through facial imagery: VLMs vs traditional architectures. Ren et al. arXiv 2602.07815 (Feb 2026). FETCHED abstract.
- Shows: 34 models, 8 datasets, 1,100 test images per model. Mean MAE VLMs 5.65, non-LLM 9.88; best VLM Gemini 3 Flash Preview 4.32 years; best specialized MiVOLO 5.10. All models struggle most under age 5 and over 65. License CC BY-NC-SA 4.0 (paper). Code link not on page.
- New vs FABLE: new and it supersedes the FABLE note on MiVOLO as the best-in-class reference (MiVOLO is still the best non-LLM, but an LLM now beats it). It also gives published reason to stop trusting InsightFace genderage (already rejected in RESULTS) and to use the Gemini label already stored.
- Experiment (non-biometric): see E1; stratify by apparent age under 5 and over 65 to measure where Gemini ages are weakest on this archive.

E3. Seeing Time: Benchmarking Chronological Reasoning and Shortcut Biases in VLMs. Zhou et al. arXiv 2606.05702 (4 Jun 2026). FETCHED abstract.
- Shows: VLMs "frequently exploit superficial cues like grayscale versus color filters to bypass authentic chronological reasoning." Code github.com/LuoRenqiang/ChronoVision (stated). Sample counts not on page.
- New vs FABLE: new and directly relevant: Gemini date labels on B&W/sepia prints may be driven by tint, not content.
- Experiment (non-biometric, cheap): for ~50 dated photos, ask the same Gemini prompt on the original, a grayscale copy and a sepia copy; measure year drift. If drift is material, add a "color-cue invariance" flag to date_labels and weight the CORAL decade model accordingly.

E4. A Matter of Time: Revealing the Structure of Time in VLMs (TIME10k). Tekaya, Waldner, Zeppelzauer. arXiv 2510.19559 (2025). FETCHED.
- Shows: 10,091 images of human-made objects (aircraft, cars, instruments, phones, ships, weapons), 1715-2024, 37 zero-shot VLMs; best EVA02-CLIP-L-14-336 MAE 6.20 yr (TAI 0.86); cars and phones MAE <=2.65, instruments and weapons MAE >30. Bezier timeline in 13-D KPCA subspace comparable to linear time probing (MAE 8.81 vs 9.53 for CLIP). Code and data stated available (tekayanidham.github.io/timeline-page).
- New vs FABLE: already listed by ID; this adds numbers. Objects, not family photos or clothing, so limited transfer; but a CLIP time-probe on stored image embeddings is CPU-trivial.
- Experiment (non-biometric): fit a linear time probe on CLIP embeddings of the 477 CORAL-labeled photos and compare with the CORAL model; low expected gain since CORAL already trains on this data.

E5. Date Estimation in the Wild of Scanned Historical Photos (Fernando et al., arXiv 2106.05618, 2021), Guess the Age of Photos (Yucedag, Jatowt, arXiv 2505.22031, 2025: humans 25.6% absolute accuracy vs 65.9% relative on a 10,150-image DEW subset; SNIPPET-ONLY), IMAGO family-album dataset (arXiv 2012.01955, 2020), Blind Dates (2310.06633, covered). Yearbook portraits (1511.02575). No new dated-family-photo dataset or VLM decade benchmark found for 2025-2026. Queries: "historical photo date estimation vision-language model 2025 decade dating benchmark"; "historical photograph dating dataset 2026 ..."; "historical photographs vision language model dating decade accuracy Gemini GPT ... 2026 study". "Seeing Time" and art-historical conformal dating (2608.18984, SNIPPET-ONLY) are the only 2026 hits; the latter is not photographic.
- Useful idea from 2608.18984 (SNIPPET-ONLY): quantile regression plus conformal calibration to output a calibrated year interval. Applied to CORAL decade output this is a non-biometric calibration experiment (split-conformal intervals on the 477 labeled photos).

E6. Temporal Image Forensics: A Review and Critical Evaluation. arXiv 2509.07591 (2025). FETCHED (first 100k chars). Content-based deep dating models "appear to exploit content bias rather than age traces"; sensor-defect dating applies to digital cameras, not scans of analog prints; dust on flatbed scanner glass noted as a possible but untested age signal. New vs FABLE: new; low value for prints. Idea: scanner-dust or border/format features are out of scope.

E7. OCR/HTR for inscriptions:
- CENTURIA: OCR-Based Field Extraction for Archaeological Pottery Metadata. arXiv 2608.30616 (Aug 2026). FETCHED (first 100k chars). 507 handwritten pottery records, 57 training images used for LoRA. SpACER-M character error (lower is better): TrOCR-large-handwritten 32.35, Florence-2-large 26.67, olmOCR 32.22, olmOCR2-7B 15.58, LightOnOCR-2-1B 18.25; after LoRA (2 epochs): olmOCR2 1.11, LightOnOCR 1.21. Data, checkpoints, code CC-BY-4.0 (github gissuvalentina/CENTURIA). Model licenses not stated.
- Shows: with only 57 labeled pages, a 1B VLM (LightOnOCR-2-1B) goes from 18% to ~1% character error on a narrow handwritten record type. Domain is Latin-script archaeology records, not photo captions.
- New vs FABLE: new (FABLE had TrOCR CER and CHURRO only; this adds a small-VLM LoRA recipe with a comparable TrOCR/Florence-2 baseline).
- CPU feasibility: 1B model inference on CPU is slow but workable for a few hundred inscriptions; LoRA fine-tuning on CPU is not realistic here.
- Experiment (non-biometric): transcribe ~20-30 owner-transcribed photo-back inscriptions with TrOCR-large-handwritten, Florence-2-large and LightOnOCR-2-1B (zero-shot) and report CER with bootstrap CIs; no fine-tuning.
- Also (SNIPPET-ONLY): FineBooks leaderboard (HF/EleutherAI) dots.mocr-3B 97.6%, OvisOCR2-0.9B 96.9%, PaddleOCR-VL-1.6 96.1%, olmOCR-2 95.7% on historical PRINTED books; handwriting not measured; no CPU timings. CHURRO (2509.19768) already covered.
- No benchmark specific to short inscriptions on photograph backs was found. Queries: "handwriting OCR on photograph backs inscriptions VLM 2025 Florence-2 TrOCR ..."; "olmOCR PaddleOCR-VL dots.ocr handwritten historical benchmark 2026 CPU small model"; "CENTURIA dataset OCR ...".

## Other apparent-age items (SNIPPET-ONLY): OpenPAE personalized age benchmark arXiv 2604.09125; MobileAgeNet 2604.17007; uncertainty disentanglement 2607.16378; fairness critique 2604.03335. Weights and licenses unchecked.

## Ranked top-8 genuinely new, testable ideas
1. E3 Seeing Time shortcut probe on Gemini date labels (grayscale vs sepia vs original), non-biometric, stored images + one prompt, cheap.
2. E2 apparent-age audit: Gemini age estimates vs documented ages, stratified (<5, >65, 20-60), plus the birth_year + age consistency check (E1); non-biometric, uses stored outputs.
3. D1 VLM/quality-score triage of face crops vs det_score x size and CR-FIQA; non-biometric, outputs an owner-review list.
4. E7 zero-shot inscription OCR bake-off (TrOCR-large, Florence-2-large, LightOnOCR-2-1B) with CER and bootstrap CIs on 20-30 owner-transcribed backs; non-biometric.
5. A1 detector recall probe (multi-scale and 2x upsample on SCRFD; optional YOLO-face comparator) with 30-photo owner audit; detection-only.
6. E5 split-conformal intervals on CORAL decade/year outputs (idea from 2608.18984), non-biometric calibration.
7. B5 check (after verification of the Idiap IJCB 2026 PDF): evaluate degradation conclusions on real hand-audited degraded slices rather than synthetic downsampling; methodological, no new compute.
8. A4/C3 degradation-tiered real old-photo sets (VintageFace 300 images, NTIRE WebPhoto-Test) as external detection-recall and FIQA sanity sets; detection/quality-only, needs data-link verification first.
