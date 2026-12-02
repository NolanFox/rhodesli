"""
Inbox Ingestion Pipeline.

Standalone script for processing uploaded files into INBOX identities.
Designed to be invoked via subprocess from the web server.

Usage:
    python core/ingest_inbox.py --file /path/to/upload.jpg --job-id abc123

Flow:
1. Accept file path and job_id
2. Detect faces with InsightFace
3. Generate PFE embeddings
4. Append to embeddings.npy atomically
5. Register faces in PhotoRegistry
6. Create INBOX identity for each face
7. Write status to data/inbox/{job_id}.status.json
8. Generate face crops to app/static/crops/
"""

import argparse
import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def generate_face_id(filename: str, face_index: int, job_id: str) -> str:
    """
    Generate a deterministic face_id from inputs.

    Args:
        filename: Source image filename
        face_index: Index of this face within the image (0-based)
        job_id: Ingestion job identifier

    Returns:
        Unique, deterministic face_id string
    """
    unique_str = f"{job_id}:{filename}:{face_index}"
    hash_bytes = hashlib.sha256(unique_str.encode()).hexdigest()[:12]
    return f"inbox_{hash_bytes}"


def write_status_file(
    inbox_dir: Path,
    job_id: str,
    status: str,
    faces_extracted: int = 0,
    identities_created: list[str] = None,
    error: str = None,
    total_files: int = None,
    files_succeeded: int = None,
    files_failed: int = None,
    errors: list[dict] = None,
    current_file: str = None,
    face_ids: list[str] = None,
) -> None:
    """
    Write job status to a JSON file.

    Args:
        inbox_dir: Directory for status files
        job_id: Job identifier
        status: Status string (processing, success, error, partial)
        faces_extracted: Number of faces found
        identities_created: List of identity IDs created
        error: Error message if status is "error"
        total_files: Total files in batch (for ZIP uploads)
        files_succeeded: Number of files processed successfully
        files_failed: Number of files that failed
        errors: List of per-file error dicts [{filename, error}]
        current_file: Name of file currently being processed
    """
    inbox_dir.mkdir(parents=True, exist_ok=True)
    status_path = inbox_dir / f"{job_id}.status.json"

    # Preserve fields from the initial status file (started_at, pid)
    existing = {}
    if status_path.exists():
        try:
            with open(status_path) as f:
                existing = json.load(f)
        except (json.JSONDecodeError, OSError):
            pass

    data = {
        "job_id": job_id,
        "status": status,
        "faces_extracted": faces_extracted,
        "identities_created": identities_created or [],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    # Carry forward started_at and pid from initial status
    if "started_at" in existing:
        data["started_at"] = existing["started_at"]
    if "pid" in existing:
        data["pid"] = existing["pid"]

    if error:
        data["error"] = error

    # Batch processing metadata
    if total_files is not None:
        data["total_files"] = total_files
    if files_succeeded is not None:
        data["files_succeeded"] = files_succeeded
    if files_failed is not None:
        data["files_failed"] = files_failed
    if errors:
        data["errors"] = errors
    if current_file:
        data["current_file"] = current_file
    if face_ids:
        data["face_ids"] = face_ids

    with open(status_path, "w") as f:
        json.dump(data, f, indent=2)


def _get_next_unidentified_number(registry) -> int:
    """
    Find the next available number for "Unidentified Person N" naming.

    Scans all existing identities for names matching the pattern and returns
    the highest number + 1.
    """
    import re

    max_number = 0
    pattern = re.compile(r"^Unidentified Person (\d+)$")

    for identity in registry.list_identities():
        name = identity.get("name") or ""
        match = pattern.match(name)
        if match:
            num = int(match.group(1))
            if num > max_number:
                max_number = num

    return max_number + 1


def create_inbox_identities(
    registry,
    faces: list[dict],
    job_id: str,
) -> list[str]:
    """
    Create INBOX identities for extracted faces, grouping similar faces.

    Similar faces (Euclidean distance < GROUPING_THRESHOLD) are grouped
    together into a single identity. This reduces user workload when
    uploading multiple photos of the same person.

    Args:
        registry: IdentityRegistry instance
        faces: List of face dicts with face_id and mu (embedding) fields
        job_id: Job identifier for provenance

    Returns:
        List of created identity IDs (one per group)
    """
    from core.grouping import group_faces
    from core.registry import IdentityState

    if not faces:
        return []

    identity_ids = []

    # Get the starting number for sequential naming
    next_number = _get_next_unidentified_number(registry)

    # Group similar faces together
    groups = group_faces(faces)

    for group in groups:
        # Collect all face_ids in this group
        face_ids = [f["face_id"] for f in group]

        # Use first face's filename for provenance
        filename = group[0].get("filename", "unknown")

        # Generate human-readable name
        name = f"Unidentified Person {next_number:03d}"
        next_number += 1

        provenance = {
            "source": "inbox_ingest",
            "job_id": job_id,
            "filename": filename,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
            "grouped_faces": len(face_ids),
        }

        identity_id = registry.create_identity(
            anchor_ids=face_ids,
            user_source="inbox_ingest",
            name=name,
            state=IdentityState.INBOX,
            provenance=provenance,
        )

        identity_ids.append(identity_id)

    return identity_ids


def _face_id_from_entry(face_entry) -> str | None:
    """Normalize legacy/string and structured face entries to face IDs."""
    if isinstance(face_entry, str):
        return face_entry
    if isinstance(face_entry, dict):
        return face_entry.get("face_id")
    return None


def _collect_registry_face_ids(registry) -> set[str]:
    """Collect all face IDs assigned anywhere in the identity registry."""
    assigned_face_ids = set()
    for identity in registry._identities.values():
        for anchor in identity.get("anchor_ids", []):
            face_id = _face_id_from_entry(anchor)
            if face_id:
                assigned_face_ids.add(face_id)
        for candidate in identity.get("candidate_ids", []):
            face_id = _face_id_from_entry(candidate)
            if face_id:
                assigned_face_ids.add(face_id)
    return assigned_face_ids


def _create_orphan_repair_identities(
    identity_registry,
    orphan_face_ids: set[str],
    job_id: str,
    repair_source: str,
) -> list[str]:
    """Create INBOX identities for orphan faces and return created IDs."""
    from core.registry import IdentityState

    created_ids = []
    repaired_at = datetime.now(timezone.utc).isoformat()
    for orphan_face_id in sorted(orphan_face_ids):
        created_ids.append(
            identity_registry.create_identity(
                anchor_ids=[orphan_face_id],
                user_source=repair_source,
                state=IdentityState.INBOX,
                provenance={
                    "source": repair_source,
                    "job_id": job_id,
                    "repaired_face_id": orphan_face_id,
                    "ingested_at": repaired_at,
                },
            )
        )
    return created_ids


def repair_batch_orphan_faces(
    identity_path: Path,
    photo_index_path: Path,
    photo_ids: list[str],
    job_id: str,
    *,
    sync_identity_history: bool = True,
) -> list[str]:
    """Repair any orphan faces left behind across a completed ingest batch."""
    if not photo_ids:
        return []

    from core.photo_registry import PhotoRegistry
    from core.registry import IdentityRegistry

    try:
        identity_registry = IdentityRegistry.load(identity_path, sync_history=sync_identity_history)
    except FileNotFoundError:
        identity_registry = IdentityRegistry(sync_history=sync_identity_history)

    try:
        photo_registry = PhotoRegistry.load(photo_index_path)
    except FileNotFoundError:
        return []

    batch_face_ids = set()
    for photo_id in photo_ids:
        batch_face_ids.update(photo_registry.get_faces_in_photo(photo_id))

    if not batch_face_ids:
        return []

    orphan_face_ids = batch_face_ids - _collect_registry_face_ids(identity_registry)
    if not orphan_face_ids:
        return []

    logger.error(
        "POST-BATCH ORPHAN FACES DETECTED: %s faces across %s photos for job %s. "
        "Face IDs: %s. Creating emergency INBOX identities.",
        len(orphan_face_ids),
        len(photo_ids),
        job_id,
        sorted(orphan_face_ids),
    )

    repaired_identity_ids = _create_orphan_repair_identities(
        identity_registry=identity_registry,
        orphan_face_ids=orphan_face_ids,
        job_id=job_id,
        repair_source="orphan_repair_batch",
    )
    identity_registry.save(identity_path)
    return repaired_identity_ids


_face_analyzer = None
_hybrid_detector = None
_hybrid_recognizer = None


def get_face_analyzer():
    """Get or create the cached InsightFace FaceAnalysis instance.

    The buffalo_l model (~300MB) takes 30-60s to load. This singleton
    ensures it loads once (at startup or first use) and is reused for
    all subsequent face detection calls.

    Only loads detection + recognition modules (AD-119). Landmarks and
    gender/age are not needed — extract_faces() only uses normed_embedding,
    det_score, and bbox.
    """
    global _face_analyzer
    if _face_analyzer is None:
        from insightface.app import FaceAnalysis

        _face_analyzer = FaceAnalysis(
            name="buffalo_l",
            allowed_modules=["detection", "recognition"],
            providers=["CPUExecutionProvider"],
        )
        _face_analyzer.prepare(ctx_id=-1, det_size=(640, 640))
        logging.info("InsightFace buffalo_l model loaded (detection+recognition only)")
    return _face_analyzer


def get_hybrid_models():
    """Get or create cached hybrid detection models (AD-114).

    Uses det_500m from buffalo_sc (20x less compute than det_10g) for
    detection, and w600k_r50 from buffalo_l for recognition. This produces
    embeddings compatible with the archive (same recognizer) but with
    significantly faster detection on CPU.

    Returns:
        Tuple of (detector, recognizer) model instances.
    """
    global _hybrid_detector, _hybrid_recognizer
    if _hybrid_detector is None or _hybrid_recognizer is None:
        import os
        from insightface.model_zoo import get_model

        models_dir = os.path.expanduser("~/.insightface/models")
        det_path = os.path.join(models_dir, "buffalo_sc", "det_500m.onnx")
        rec_path = os.path.join(models_dir, "buffalo_l", "w600k_r50.onnx")

        if not os.path.exists(det_path) or not os.path.exists(rec_path):
            logging.warning("Hybrid models not found, falling back to buffalo_l")
            return None, None

        _hybrid_detector = get_model(det_path, providers=["CPUExecutionProvider"])
        _hybrid_detector.prepare(ctx_id=0, input_size=(640, 640))

        _hybrid_recognizer = get_model(rec_path, providers=["CPUExecutionProvider"])
        _hybrid_recognizer.prepare(ctx_id=0)

        logging.info("Hybrid detection models loaded (det_500m + w600k_r50)")
    return _hybrid_detector, _hybrid_recognizer


def detect_faces(filepath: Path, prefer_hybrid: bool = False) -> tuple:
    """Detect faces using ML service with automatic local fallback.

    Tries the external ML service first (if ML_SERVICE_URL is configured).
    On any failure (timeout, connection error, format error), falls back
    to local InsightFace detection via extract_faces().

    Returns same tuple as extract_faces(): (faces_list, width, height)

    Feature flag: ML_SERVICE_URL env var. Empty/unset = local only.
    Added Session 117 (TOOLS-002 Phase 3).
    """
    import numpy as np

    from core.ml_client import MLServiceClient
    from core.pfe import create_pfe

    client = MLServiceClient()

    if client.is_configured:
        try:
            import asyncio
            import time

            # Ingestion runs in a worker or CLI. In an already-running loop,
            # use the local fallback without creating an unawaited coroutine.
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                raise RuntimeError("Remote detection requires a synchronous worker")

            async def detect_once():
                # The HTTP client belongs to this event loop.
                try:
                    return await client.detect_and_embed(str(filepath))
                finally:
                    await client.close()

            start = time.perf_counter()
            result = asyncio.run(detect_once())
            elapsed_ms = int((time.perf_counter() - start) * 1000)

            # Transform ML service response to PFE format
            faces = []
            img_size = result.get("image_size", {})
            if isinstance(img_size, dict):
                w, h = img_size.get("width", 0), img_size.get("height", 0)
            else:
                w, h = img_size[0], img_size[1]
            image_shape = (h, w)

            for face_data_raw in result.get("faces", []):
                embedding = np.array(face_data_raw["embedding"], dtype=np.float32)
                raw_norm = float(np.linalg.norm(embedding))
                # Normalize embedding (same as InsightFace's normed_embedding)
                normed = embedding / raw_norm if raw_norm > 0 else embedding

                face_data = {
                    "filename": filepath.name,
                    "filepath": str(filepath),
                    "embedding": normed,
                    # The service returns a unit vector plus the original recognition norm.
                    "quality": float(face_data_raw.get("quality", raw_norm)),
                    "det_score": float(face_data_raw["det_score"]),
                    "bbox": face_data_raw["bbox"],
                }

                pfe = create_pfe(face_data, image_shape)
                faces.append(pfe)

            logging.info(
                "[ml-service] %d face(s) in %dms from %s",
                len(faces),
                elapsed_ms,
                filepath.name,
            )
            return faces, w, h

        except Exception as e:
            logging.warning(
                "[ml-service] Failed for %s, falling back to local: %s",
                filepath.name,
                e,
            )

    # Fallback: local InsightFace detection
    return extract_faces(filepath, prefer_hybrid=prefer_hybrid)


def extract_faces(filepath: Path, prefer_hybrid: bool = False) -> list[dict]:
    """
    Extract faces from an image using InsightFace.

    This function contains the heavy ML imports and processing.

    Args:
        filepath: Path to image file
        prefer_hybrid: If True, use hybrid models (det_500m + w600k_r50) when
            available. This avoids loading the full buffalo_l model, which is
            critical when running in-process on memory-constrained environments
            like Railway (AD-161). Falls back to buffalo_l if hybrid unavailable.

    Returns:
        Tuple of (faces list, image_width, image_height)
    """
    # If hybrid models preferred and available, delegate (AD-161: avoids OOM)
    if prefer_hybrid:
        global _hybrid_detector, _hybrid_recognizer
        if _hybrid_detector is not None and _hybrid_recognizer is not None:
            return extract_faces_hybrid(filepath)
        # Check if they can be loaded
        det, rec = get_hybrid_models()
        if det is not None and rec is not None:
            return extract_faces_hybrid(filepath)

    # Defer heavy imports
    import cv2
    import numpy as np

    from core.crop_faces import read_scan_bgr
    from core.pfe import create_pfe

    if not filepath.exists():
        raise FileNotFoundError(f"Image not found: {filepath}")

    img = read_scan_bgr(filepath)
    if img is None:
        raise ValueError(f"Could not read image: {filepath}")

    image_height, image_width = img.shape[:2]
    image_shape = (image_height, image_width)

    analyzer = get_face_analyzer()
    faces = analyzer.get(img)

    # AD-204: Close-crop fallback for non-hybrid path
    if not faces:
        pad_ratio = 0.4
        pad_h = int(image_height * pad_ratio)
        pad_w = int(image_width * pad_ratio)
        padded = cv2.copyMakeBorder(img, pad_h, pad_h, pad_w, pad_w, cv2.BORDER_CONSTANT, value=(128, 128, 128))
        faces = analyzer.get(padded)
        if faces:
            logging.info(f"[buffalo_l] Close-crop fallback: padded {pad_ratio:.0%}, found {len(faces)} face(s)")
            for face in faces:
                face.bbox[0] -= pad_w
                face.bbox[1] -= pad_h
                face.bbox[2] -= pad_w
                face.bbox[3] -= pad_h

    results = []

    for face in faces:
        embedding = face.normed_embedding
        raw_norm = float(np.linalg.norm(face.embedding))
        det_score = float(face.det_score)
        bbox = face.bbox.tolist()

        face_data = {
            "filename": filepath.name,
            "filepath": str(filepath),
            "embedding": embedding,
            "quality": raw_norm,
            "det_score": det_score,
            "bbox": bbox,
        }

        pfe = create_pfe(face_data, image_shape)
        results.append(pfe)

    return results, image_width, image_height


def extract_faces_hybrid(filepath: Path):
    """Extract faces using hybrid detection: det_500m + w600k_r50 (AD-114).

    Uses buffalo_sc's lightweight detector (500M FLOPs vs 10G) for fast face
    detection, then buffalo_l's ResNet50 recognizer for archive-compatible
    embeddings. Falls back to full buffalo_l if hybrid models aren't available.

    Returns same format as extract_faces: (results, width, height).
    """
    import time as _time
    import cv2
    import numpy as np
    from insightface.utils.face_align import norm_crop
    from core.crop_faces import read_scan_bgr
    from core.pfe import create_pfe

    if not filepath.exists():
        raise FileNotFoundError(f"Image not found: {filepath}")

    t0 = _time.time()
    detector, recognizer = get_hybrid_models()
    model_load_time = _time.time() - t0
    if detector is None or recognizer is None:
        logging.warning(
            f"[hybrid] Models unavailable (load check: {model_load_time:.2f}s), "
            f"falling back to extract_faces (full buffalo_l)"
        )
        return extract_faces(filepath)

    logging.info(
        f"[hybrid] Using det_500m + w600k_r50 "
        f"(model access: {model_load_time:.3f}s, "
        f"cached={_hybrid_detector is not None})"
    )

    t_read = _time.time()
    img = read_scan_bgr(filepath)
    if img is None:
        raise ValueError(f"Could not read image: {filepath}")

    image_height, image_width = img.shape[:2]
    image_shape = (image_height, image_width)
    logging.info(f"[hybrid] Image read: {_time.time() - t_read:.3f}s ({image_width}x{image_height})")

    t_det = _time.time()
    bboxes, kpss = detector.detect(img, max_num=0, metric="default")
    det_time = _time.time() - t_det
    logging.info(f"[hybrid] Detection: {det_time:.3f}s ({len(bboxes)} faces)")

    # AD-204: Close-crop fallback — if no faces detected, pad the image and retry.
    # InsightFace anchors expect faces to be a fraction of the frame. Extreme close-crops
    # (face fills 90%+ of image) fail detection. Adding a 40% border simulates a wider shot.
    _used_padding = False
    if len(bboxes) == 0:
        pad_ratio = 0.4
        pad_h = int(image_height * pad_ratio)
        pad_w = int(image_width * pad_ratio)
        padded = cv2.copyMakeBorder(img, pad_h, pad_h, pad_w, pad_w, cv2.BORDER_CONSTANT, value=(128, 128, 128))
        bboxes_p, kpss_p = detector.detect(padded, max_num=0, metric="default")
        if len(bboxes_p) > 0:
            # Keep landmarks in padded-image space for norm_crop alignment.
            # Only adjust bboxes back to original image space for storage.
            bboxes, kpss = bboxes_p, kpss_p
            img = padded  # norm_crop needs padded image with padded-space landmarks
            _used_padding = True
            logging.info(f"[hybrid] Close-crop fallback: padded {pad_ratio:.0%}, found {len(bboxes)} face(s)")

    t_rec = _time.time()
    results = []
    for i in range(len(bboxes)):
        kps = kpss[i] if kpss is not None else None
        if kps is None:
            continue

        det_score = float(bboxes[i][4])
        bbox = bboxes[i][:4].tolist()

        # AD-204: If padding was used, bbox is in padded space — convert back to original
        if _used_padding:
            bbox = [
                bbox[0] - pad_w,
                bbox[1] - pad_h,
                bbox[2] - pad_w,
                bbox[3] - pad_h,
            ]

        # Align face using 5-point landmarks, then run recognition
        # Note: kps stays in padded space, img is padded — norm_crop works correctly
        aligned = norm_crop(img, kps, image_size=112)
        emb = recognizer.get_feat(aligned).flatten()
        raw_norm = float(np.linalg.norm(emb))
        emb = emb / np.linalg.norm(emb)

        face_data = {
            "filename": filepath.name,
            "filepath": str(filepath),
            "embedding": emb,
            "quality": raw_norm,
            "det_score": det_score,
            "bbox": bbox,
        }

        pfe = create_pfe(face_data, image_shape)
        results.append(pfe)

    rec_time = _time.time() - t_rec
    total_time = _time.time() - t0
    logging.info(
        f"[hybrid] Recognition: {rec_time:.3f}s ({len(results)} faces) | "
        f"Total extract: {total_time:.3f}s "
        f"(model={model_load_time:.3f}s det={det_time:.3f}s rec={rec_time:.3f}s)"
    )

    return results, image_width, image_height


def generate_crop(
    face: dict,
    crops_dir: Path,
) -> str:
    """
    Generate a face crop image.

    Args:
        face: Face dict with filepath and bbox
        crops_dir: Output directory for crops

    Returns:
        Filename of the generated crop
    """
    # Defer heavy imports
    import cv2

    from core.crop_faces import add_padding, read_scan_bgr

    filepath = Path(face["filepath"])
    bbox = face["bbox"]
    face_id = face["face_id"]

    img = read_scan_bgr(filepath)
    if img is None:
        logger.warning(f"Could not read image for crop: {filepath}")
        return None

    from math import isfinite

    if len(bbox) != 4 or not all(isfinite(coord) for coord in bbox):
        logger.warning("Ignoring an invalid face bounding box")
        return None
    x1, y1, x2, y2 = add_padding(bbox, img.shape)
    if x1 >= x2 or y1 >= y2:
        logger.warning("Ignoring an empty face crop")
        return None
    crop = img[y1:y2, x1:x2]

    crops_dir.mkdir(parents=True, exist_ok=True)

    crop_filename = f"{face_id}.jpg"
    crop_path = crops_dir / crop_filename

    if not cv2.imwrite(str(crop_path), crop, [cv2.IMWRITE_JPEG_QUALITY, 95]):
        logger.warning("Could not write the face crop")
        return None
    return crop_filename


def is_image_file(filename: str) -> bool:
    """Check if filename has an image extension."""
    image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".tif"}
    return Path(filename).suffix.lower() in image_extensions


def process_single_image(
    filepath: Path,
    job_id: str,
    file_index: int,
    embeddings_path: Path,
    photo_index_path: Path,
    identity_path: Path,
    crops_dir: Path,
    file_hash_path: Path = None,
    source: str = "",
    collection: str = "",
    prefer_hybrid: bool = False,
    uploaded_by: str = "",
    upload_date: str = "",
    detector=None,
    *,
    sync_identity_history: bool = True,
) -> dict:
    """
    Process a single image file (internal helper).

    Args:
        filepath: Path to image file
        job_id: Job identifier
        file_index: Index for unique face_id generation in batch
        embeddings_path: Path to embeddings.npy
        photo_index_path: Path to photo_index.json
        identity_path: Path to identities.json
        crops_dir: Path to crops directory
        file_hash_path: Path to file_hashes.json (for idempotency)
        source: Provenance/origin label (e.g., "Betty Capeluto's Album")
        collection: Archive classification (e.g., "Betty Capeluto Miami Collection"). Defaults to source if empty.
        uploaded_by: Email or name of the uploader
        upload_date: ISO timestamp when the photo was uploaded

    Returns:
        Result dict with faces_extracted, identity_ids, skipped_duplicate, or error
    """
    from core.embeddings_io import atomic_append_embeddings
    from core.file_hash_registry import FileHashRegistry
    from core.photo_registry import PhotoRegistry
    from core.registry import IdentityRegistry
    from core.ui_safety import has_surrogate_escapes

    # GUARDRAIL: Warn about filenames with surrogate escapes (but don't modify)
    # These will cause issues at the UI layer but we preserve data fidelity here
    filename_str = str(filepath.name)
    if has_surrogate_escapes(filename_str):
        logger.warning(
            f"Filename contains surrogate escapes (invalid UTF-8): {repr(filename_str)}. "
            "This may cause display issues in the web UI."
        )

    # IDEMPOTENCY CHECK: Skip if file content already processed
    file_hash = None
    if file_hash_path and filepath.exists():
        file_hash_registry = FileHashRegistry.load(file_hash_path)
        file_hash = FileHashRegistry.compute_hash(filepath)
        existing = file_hash_registry.lookup(file_hash)
        if existing:
            logger.info(
                f"Skipping {filepath.name}: already processed as {existing['filename']} (hash: {file_hash[:12]}...)"
            )
            return {
                "faces_extracted": len(existing["face_ids"]),
                "identity_ids": [],  # Don't create new identities
                "skipped_duplicate": True,
                "existing_face_ids": existing["face_ids"],
            }

    # Extract faces — tries ML service first, falls back to local (Session 117)
    result = (detector or detect_faces)(filepath, prefer_hybrid=prefer_hybrid)
    if isinstance(result, tuple):
        faces, image_width, image_height = result
    else:
        # Backward compatibility if extract_faces returns just a list
        faces = result
        image_width, image_height = 0, 0

    # Generate face_ids and append embeddings (only if faces found)
    if faces:
        for i, face in enumerate(faces):
            face["face_id"] = generate_face_id(f"{file_index}_{filepath.name}", i, job_id)
        atomic_append_embeddings(embeddings_path, faces)

    # Register photo in registry regardless of whether faces were found.
    # Every uploaded photo belongs in the archive — face detection is supplementary.
    photo_id = f"inbox_{job_id}_{file_index}_{filepath.stem}"
    try:
        photo_registry = PhotoRegistry.load(photo_index_path)
    except FileNotFoundError:
        photo_registry = PhotoRegistry()

    # Use relative path (raw_photos/filename.jpg) per data model rules
    relative_path = f"raw_photos/{filepath.name}"

    # Copy source image to raw_photos/ so it's served correctly
    # (on production, the file lives in uploads/{job_id}/ but must be in raw_photos/)
    import shutil

    data_dir = photo_index_path.parent if photo_index_path else Path("data")
    raw_photos_dir = data_dir.parent / "raw_photos"
    raw_photos_dir.mkdir(parents=True, exist_ok=True)
    dest_path = raw_photos_dir / filepath.name
    if not dest_path.exists():
        try:
            shutil.copy2(filepath, dest_path)
            logger.info(f"Copied {filepath.name} to {raw_photos_dir}")
        except Exception as e:
            logger.warning(f"Failed to copy {filepath.name} to raw_photos: {e}")
    if faces:
        for face in faces:
            photo_registry.register_face(photo_id, relative_path, face["face_id"], source=source)
    else:
        # Register photo with no faces — still appears in Photos browse
        photo_registry.register_photo(photo_id, relative_path, source=source)

    # Store image dimensions for face overlay positioning (critical for R2 mode)
    if image_width > 0 and image_height > 0:
        photo_registry.set_dimensions(photo_id, image_width, image_height)

    # Set collection (defaults to source if not explicitly provided)
    effective_collection = collection or source or "Uncategorized"
    photo_registry.set_collection(photo_id, effective_collection)

    # Store upload provenance — always set upload_date (Lesson 118: missing upload_date)
    if not upload_date:
        from datetime import datetime, timezone

        upload_date = datetime.now(timezone.utc).isoformat()
    provenance = {"upload_date": upload_date, "job_id": job_id}
    if uploaded_by:
        provenance["uploaded_by"] = uploaded_by
    photo_registry.set_metadata(photo_id, provenance)

    photo_registry.save(photo_index_path)

    # Extract EXIF metadata and store on the photo record
    try:
        from core.exif import extract_exif

        exif_data = extract_exif(filepath)
        if exif_data:
            exif_metadata = {}
            if "date_taken" in exif_data:
                exif_metadata["date_taken"] = exif_data["date_taken"]
            if "camera" in exif_data:
                exif_metadata["camera"] = exif_data["camera"]
            if "gps_lat" in exif_data and "gps_lon" in exif_data:
                exif_metadata["location"] = f"{exif_data['gps_lat']}, {exif_data['gps_lon']}"
            if exif_metadata:
                photo_registry.set_metadata(photo_id, exif_metadata)
                photo_registry.save(photo_index_path)
                logger.info(f"EXIF metadata stored for {filepath.name}: {list(exif_metadata.keys())}")
    except Exception as e:
        # EXIF extraction is best-effort — never fail ingestion for it
        logger.debug(f"EXIF extraction skipped for {filepath.name}: {e}")

    # Create INBOX identities
    try:
        identity_registry = IdentityRegistry.load(identity_path, sync_history=sync_identity_history)
    except FileNotFoundError:
        identity_registry = IdentityRegistry(sync_history=sync_identity_history)

    identity_ids = create_inbox_identities(
        registry=identity_registry,
        faces=faces,
        job_id=job_id,
    )

    identity_registry.save(identity_path)

    # POST-INGEST VALIDATION: Verify every face has an identity.
    # If not, this is an orphan face bug — log ERROR and create missing identities.
    if faces:
        all_face_ids = {f["face_id"] for f in faces}
        orphan_faces = all_face_ids - _collect_registry_face_ids(identity_registry)
        if orphan_faces:
            logger.error(
                f"POST-INGEST ORPHAN FACES DETECTED: {len(orphan_faces)} faces "
                f"in photo {filepath.name} have no identity. Face IDs: {orphan_faces}. "
                f"Creating emergency INBOX identities."
            )
            repaired_identity_ids = _create_orphan_repair_identities(
                identity_registry=identity_registry,
                orphan_face_ids=orphan_faces,
                job_id=job_id,
                repair_source="orphan_repair",
            )
            identity_registry.save(identity_path)
            identity_ids.extend(repaired_identity_ids)

    # Generate crops
    for face in faces:
        generate_crop(face, crops_dir)

    # Register file hash for idempotency (after successful processing)
    if file_hash_path and file_hash:
        file_hash_registry = FileHashRegistry.load(file_hash_path)
        file_hash_registry.register_file(
            file_hash=file_hash,
            face_ids=[f["face_id"] for f in faces],
            job_id=job_id,
            filename=filepath.name,
        )
        file_hash_registry.save(file_hash_path)

    return {
        "faces_extracted": len(faces),
        "identity_ids": identity_ids,
        "face_ids": [f["face_id"] for f in faces],
        "photo_id": photo_id,
    }


def process_uploaded_file(
    filepath: Path,
    job_id: str,
    data_dir: Path = None,
    crops_dir: Path = None,
    source: str = "",
    collection: str = "",
    prefer_hybrid: bool = False,
) -> dict:
    """
    Main entry point for processing an uploaded file.

    Handles both single images and ZIP archives. For ZIP files,
    processes each image independently with error isolation.

    Args:
        filepath: Path to uploaded image or ZIP
        job_id: Unique job identifier
        data_dir: Data directory (default: project/data)
        crops_dir: Crops output directory (default: project/app/static/crops)
        source: Provenance/origin label (e.g., "Betty Capeluto's Album")
        collection: Archive classification. Defaults to source if empty.

    Returns:
        Result dict with status, faces_extracted, identities_created
    """

    project_root = Path(__file__).resolve().parent.parent

    if data_dir is None:
        data_dir = project_root / "data"

    if crops_dir is None:
        crops_dir = project_root / "app" / "static" / "crops"

    inbox_dir = data_dir / "inbox"
    embeddings_path = data_dir / "embeddings.npy"
    identity_path = data_dir / "identities.json"
    photo_index_path = data_dir / "photo_index.json"
    file_hash_path = data_dir / "file_hashes.json"

    # Write initial status
    write_status_file(inbox_dir, job_id, "processing")

    # Check if ZIP file
    if filepath.suffix.lower() == ".zip":
        return _process_zip_file(
            filepath=filepath,
            job_id=job_id,
            inbox_dir=inbox_dir,
            embeddings_path=embeddings_path,
            photo_index_path=photo_index_path,
            identity_path=identity_path,
            crops_dir=crops_dir,
            file_hash_path=file_hash_path,
            source=source,
            collection=collection,
            prefer_hybrid=prefer_hybrid,
        )

    # Single image processing
    try:
        logger.info(f"Extracting faces from {filepath}")
        result = process_single_image(
            filepath=filepath,
            job_id=job_id,
            file_index=0,
            embeddings_path=embeddings_path,
            photo_index_path=photo_index_path,
            identity_path=identity_path,
            crops_dir=crops_dir,
            file_hash_path=file_hash_path,
            source=source,
            collection=collection,
            prefer_hybrid=prefer_hybrid,
        )

        logger.info(f"Found {result['faces_extracted']} face(s)")

        write_status_file(
            inbox_dir,
            job_id,
            "success",
            faces_extracted=result["faces_extracted"],
            identities_created=result["identity_ids"],
            total_files=1,
            files_succeeded=1,
            files_failed=0,
            face_ids=result.get("face_ids", []),
        )

        return {
            "status": "success",
            "faces_extracted": result["faces_extracted"],
            "identities_created": result["identity_ids"],
            "face_ids": result.get("face_ids", []),
        }

    except Exception as e:
        logger.error(f"Error processing {filepath}: {e}")
        write_status_file(
            inbox_dir,
            job_id,
            "error",
            error=str(e),
            total_files=1,
            files_succeeded=0,
            files_failed=1,
            errors=[{"filename": filepath.name, "error": str(e)}],
        )
        return {
            "status": "error",
            "error": str(e),
        }


def _process_zip_file(
    filepath: Path,
    job_id: str,
    inbox_dir: Path,
    embeddings_path: Path,
    photo_index_path: Path,
    identity_path: Path,
    crops_dir: Path,
    file_hash_path: Path = None,
    source: str = "",
    collection: str = "",
    prefer_hybrid: bool = False,
) -> dict:
    """
    Process a ZIP archive containing multiple images.

    Per-file error isolation ensures a single corrupt image
    does not abort the entire batch.

    Args:
        filepath: Path to ZIP file
        job_id: Job identifier
        inbox_dir: Path for status files
        embeddings_path: Path to embeddings.npy
        photo_index_path: Path to photo_index.json
        identity_path: Path to identities.json
        crops_dir: Path to crops directory
        file_hash_path: Path to file_hashes.json (for idempotency)
        source: Provenance/origin label
        collection: Archive classification. Defaults to source if empty.

    Returns:
        Result dict with aggregated status
    """
    import tempfile
    import zipfile

    logger.info(f"Processing ZIP archive: {filepath}")

    try:
        with zipfile.ZipFile(filepath, "r") as zf:
            # Filter to image files only (skip __MACOSX, .DS_Store, etc.)
            image_files = [
                name
                for name in zf.namelist()
                if is_image_file(name)
                and not name.startswith("__MACOSX")
                and not name.startswith(".")
                and "/" not in name.split("/")[-1].startswith(".")
            ]

            total_files = len(image_files)
            if total_files == 0:
                write_status_file(
                    inbox_dir,
                    job_id,
                    "success",
                    faces_extracted=0,
                    total_files=0,
                    files_succeeded=0,
                    files_failed=0,
                )
                return {
                    "status": "success",
                    "faces_extracted": 0,
                    "identities_created": [],
                    "total_files": 0,
                }

            logger.info(f"Found {total_files} image(s) in ZIP")

            # Track aggregated results
            total_faces = 0
            all_identity_ids = []
            all_face_ids = []
            files_succeeded = 0
            files_failed = 0
            errors = []

            # Process each image with error isolation
            with tempfile.TemporaryDirectory() as tmpdir:
                tmpdir_path = Path(tmpdir)

                for file_index, image_name in enumerate(image_files):
                    # Update progress status
                    write_status_file(
                        inbox_dir,
                        job_id,
                        "processing",
                        faces_extracted=total_faces,
                        identities_created=all_identity_ids,
                        total_files=total_files,
                        files_succeeded=files_succeeded,
                        files_failed=files_failed,
                        current_file=image_name,
                    )

                    try:
                        # Extract single file to temp dir
                        extracted_path = tmpdir_path / Path(image_name).name
                        with zf.open(image_name) as src, open(extracted_path, "wb") as dst:
                            dst.write(src.read())

                        logger.info(f"Processing [{file_index + 1}/{total_files}]: {image_name}")

                        result = process_single_image(
                            filepath=extracted_path,
                            job_id=job_id,
                            file_index=file_index,
                            embeddings_path=embeddings_path,
                            photo_index_path=photo_index_path,
                            identity_path=identity_path,
                            crops_dir=crops_dir,
                            file_hash_path=file_hash_path,
                            source=source,
                            collection=collection,
                            prefer_hybrid=prefer_hybrid,
                        )

                        total_faces += result["faces_extracted"]
                        all_identity_ids.extend(result["identity_ids"])
                        all_face_ids.extend(result.get("face_ids", []))
                        files_succeeded += 1

                        if result.get("skipped_duplicate"):
                            logger.info("  Skipped (duplicate)")
                        else:
                            logger.info(f"  Found {result['faces_extracted']} face(s)")

                    except Exception as e:
                        # Error isolation: log and continue
                        logger.error(f"  Error processing {image_name}: {e}")
                        files_failed += 1
                        errors.append(
                            {
                                "filename": image_name,
                                "error": str(e),
                            }
                        )

            # Determine final status
            if files_failed == 0:
                final_status = "success"
            elif files_succeeded == 0:
                final_status = "error"
            else:
                final_status = "partial"  # Some succeeded, some failed

            write_status_file(
                inbox_dir,
                job_id,
                final_status,
                faces_extracted=total_faces,
                identities_created=all_identity_ids,
                total_files=total_files,
                files_succeeded=files_succeeded,
                files_failed=files_failed,
                errors=errors if errors else None,
                face_ids=all_face_ids,
            )

            return {
                "status": final_status,
                "faces_extracted": total_faces,
                "identities_created": all_identity_ids,
                "face_ids": all_face_ids,
                "total_files": total_files,
                "files_succeeded": files_succeeded,
                "files_failed": files_failed,
                "errors": errors,
            }

    except zipfile.BadZipFile as e:
        logger.error(f"Invalid ZIP file: {e}")
        write_status_file(
            inbox_dir,
            job_id,
            "error",
            error=f"Invalid ZIP file: {e}",
        )
        return {
            "status": "error",
            "error": f"Invalid ZIP file: {e}",
        }
    except Exception as e:
        logger.error(f"Error processing ZIP: {e}")
        write_status_file(
            inbox_dir,
            job_id,
            "error",
            error=str(e),
        )
        return {
            "status": "error",
            "error": str(e),
        }


def process_directory(
    directory: Path,
    job_id: str,
    data_dir: Path = None,
    crops_dir: Path = None,
    source: str = "",
    collection: str = "",
    prefer_hybrid: bool = False,
    uploaded_by: str = "",
    upload_date: str = "",
    detector=None,
    *,
    sync_identity_history: bool = True,
) -> dict:
    """
    Process a directory of uploaded files (images and/or ZIPs).

    Each file is processed independently with error isolation.
    ZIP files are extracted and their contents processed.

    Args:
        directory: Path to directory containing uploaded files
        job_id: Unique job identifier
        data_dir: Data directory (default: project/data)
        crops_dir: Crops output directory (default: project/app/static/crops)
        source: Provenance/origin label
        collection: Archive classification. Defaults to source if empty.
        uploaded_by: Email or name of the uploader
        upload_date: ISO timestamp when the photo was uploaded

    Returns:
        Result dict with aggregated status
    """
    project_root = Path(__file__).resolve().parent.parent

    if data_dir is None:
        data_dir = project_root / "data"

    if crops_dir is None:
        crops_dir = project_root / "app" / "static" / "crops"

    inbox_dir = data_dir / "inbox"
    embeddings_path = data_dir / "embeddings.npy"
    identity_path = data_dir / "identities.json"
    photo_index_path = data_dir / "photo_index.json"
    file_hash_path = data_dir / "file_hashes.json"

    # Collect all files to process (expand ZIPs)
    files_to_process = []
    zip_files = []

    for item in sorted(directory.iterdir()):
        if item.is_file():
            if item.suffix.lower() == ".zip":
                zip_files.append(item)
            elif is_image_file(item.name):
                files_to_process.append(item)

    # Count total files (images directly + images inside ZIPs)
    total_images = len(files_to_process)
    zip_image_counts = {}

    import tempfile
    import zipfile

    # Pre-scan ZIPs to count images
    for zf_path in zip_files:
        try:
            with zipfile.ZipFile(zf_path, "r") as zf:
                image_names = [
                    name
                    for name in zf.namelist()
                    if is_image_file(name)
                    and not name.startswith("__MACOSX")
                    and not name.startswith(".")
                    and not name.split("/")[-1].startswith(".")
                ]
                zip_image_counts[zf_path] = image_names
                total_images += len(image_names)
        except zipfile.BadZipFile:
            # Will be counted as 1 failed file
            total_images += 1

    # Write initial status
    write_status_file(
        inbox_dir,
        job_id,
        "processing",
        total_files=total_images,
        files_succeeded=0,
        files_failed=0,
    )

    # Track aggregated results
    total_faces = 0
    all_identity_ids = []
    all_face_ids = []
    all_photo_ids = []
    files_succeeded = 0
    files_failed = 0
    errors = []
    file_index = 0

    # Process standalone images
    for img_path in files_to_process:
        write_status_file(
            inbox_dir,
            job_id,
            "processing",
            faces_extracted=total_faces,
            identities_created=all_identity_ids,
            total_files=total_images,
            files_succeeded=files_succeeded,
            files_failed=files_failed,
            current_file=img_path.name,
        )

        try:
            logger.info(f"Processing [{file_index + 1}/{total_images}]: {img_path.name}")

            result = process_single_image(
                filepath=img_path,
                job_id=job_id,
                file_index=file_index,
                embeddings_path=embeddings_path,
                photo_index_path=photo_index_path,
                identity_path=identity_path,
                crops_dir=crops_dir,
                file_hash_path=file_hash_path,
                source=source,
                collection=collection,
                prefer_hybrid=prefer_hybrid,
                uploaded_by=uploaded_by,
                upload_date=upload_date,
                detector=detector,
                sync_identity_history=sync_identity_history,
            )

            total_faces += result["faces_extracted"]
            all_identity_ids.extend(result["identity_ids"])
            all_face_ids.extend(result.get("face_ids", []))
            if result.get("photo_id"):
                all_photo_ids.append(result["photo_id"])
            files_succeeded += 1
            if result.get("skipped_duplicate"):
                logger.info("  Skipped (duplicate)")
            else:
                logger.info(f"  Found {result['faces_extracted']} face(s)")

        except Exception as e:
            logger.error(f"  Error processing {img_path.name}: {e}")
            files_failed += 1
            errors.append(
                {
                    "filename": img_path.name,
                    "error": str(e),
                }
            )

        file_index += 1

    # Process ZIP files
    for zf_path in zip_files:
        try:
            with zipfile.ZipFile(zf_path, "r") as zf:
                image_names = zip_image_counts.get(zf_path, [])

                with tempfile.TemporaryDirectory() as tmpdir:
                    tmpdir_path = Path(tmpdir)

                    for image_name in image_names:
                        write_status_file(
                            inbox_dir,
                            job_id,
                            "processing",
                            faces_extracted=total_faces,
                            identities_created=all_identity_ids,
                            total_files=total_images,
                            files_succeeded=files_succeeded,
                            files_failed=files_failed,
                            current_file=f"{zf_path.name}:{image_name}",
                        )

                        try:
                            # Extract single file to temp dir
                            extracted_path = tmpdir_path / Path(image_name).name
                            with zf.open(image_name) as src, open(extracted_path, "wb") as dst:
                                dst.write(src.read())

                            logger.info(f"Processing [{file_index + 1}/{total_images}]: {zf_path.name}:{image_name}")

                            result = process_single_image(
                                filepath=extracted_path,
                                job_id=job_id,
                                file_index=file_index,
                                embeddings_path=embeddings_path,
                                photo_index_path=photo_index_path,
                                identity_path=identity_path,
                                crops_dir=crops_dir,
                                file_hash_path=file_hash_path,
                                source=source,
                                collection=collection,
                                prefer_hybrid=prefer_hybrid,
                                uploaded_by=uploaded_by,
                                upload_date=upload_date,
                                detector=detector,
                                sync_identity_history=sync_identity_history,
                            )

                            total_faces += result["faces_extracted"]
                            all_identity_ids.extend(result["identity_ids"])
                            all_face_ids.extend(result.get("face_ids", []))
                            if result.get("photo_id"):
                                all_photo_ids.append(result["photo_id"])
                            files_succeeded += 1
                            if result.get("skipped_duplicate"):
                                logger.info("  Skipped (duplicate)")
                            else:
                                logger.info(f"  Found {result['faces_extracted']} face(s)")

                        except Exception as e:
                            logger.error(f"  Error processing {image_name}: {e}")
                            files_failed += 1
                            errors.append(
                                {
                                    "filename": f"{zf_path.name}:{image_name}",
                                    "error": str(e),
                                }
                            )

                        file_index += 1

        except zipfile.BadZipFile as e:
            logger.error(f"Invalid ZIP file {zf_path.name}: {e}")
            files_failed += 1
            errors.append(
                {
                    "filename": zf_path.name,
                    "error": f"Invalid ZIP file: {e}",
                }
            )

    # Determine final status
    if files_failed == 0:
        final_status = "success"
    elif files_succeeded == 0:
        final_status = "error"
    else:
        final_status = "partial"

    repaired_identity_ids = repair_batch_orphan_faces(
        identity_path=identity_path,
        photo_index_path=photo_index_path,
        photo_ids=all_photo_ids,
        job_id=job_id,
        sync_identity_history=sync_identity_history,
    )
    if repaired_identity_ids:
        all_identity_ids.extend(repaired_identity_ids)

    write_status_file(
        inbox_dir,
        job_id,
        final_status,
        faces_extracted=total_faces,
        identities_created=all_identity_ids,
        total_files=total_images,
        files_succeeded=files_succeeded,
        files_failed=files_failed,
        errors=errors if errors else None,
        face_ids=all_face_ids,
    )

    return {
        "status": final_status,
        "faces_extracted": total_faces,
        "identities_created": all_identity_ids,
        "face_ids": all_face_ids,
        "photo_ids": all_photo_ids,
        "total_files": total_images,
        "files_succeeded": files_succeeded,
        "files_failed": files_failed,
        "errors": errors,
    }


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Process uploaded file(s) for inbox ingestion")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--file",
        type=Path,
        help="Path to uploaded file (single image or ZIP)",
    )
    group.add_argument(
        "--directory",
        type=Path,
        help="Path to directory containing uploaded files",
    )
    parser.add_argument(
        "--job-id",
        type=str,
        required=True,
        help="Unique job identifier",
    )
    parser.add_argument(
        "--source",
        type=str,
        default="",
        help="Provenance/origin label (e.g., 'Betty Capeluto\\'s Album')",
    )
    parser.add_argument(
        "--collection",
        type=str,
        default="",
        help="Archive classification (e.g., 'Betty Capeluto Miami Collection'). Defaults to --source if empty.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Data directory (default: from DATA_DIR env var or 'data/')",
    )
    parser.add_argument(
        "--crops-dir",
        type=Path,
        default=None,
        help="Crops output directory (default: app/static/crops/)",
    )
    parser.add_argument(
        "--upload-date",
        type=str,
        default="",
        help="ISO 8601 upload date (default: current UTC time)",
    )
    parser.add_argument(
        "--uploaded-by",
        type=str,
        default="",
        help="Email of the uploader",
    )
    parser.add_argument(
        "--community",
        type=str,
        default="",
        help="Community slug to auto-assign photos to (e.g., 'rhodes', 'fox-family')",
    )
    args = parser.parse_args()

    # Resolve data_dir: CLI arg > DATA_DIR env var > default
    data_dir = args.data_dir
    if data_dir is None:
        env_data_dir = os.environ.get("DATA_DIR")
        if env_data_dir:
            data_dir = Path(env_data_dir)

    # Default upload_date to current UTC time if not provided
    upload_date = args.upload_date
    if not upload_date:
        from datetime import datetime, timezone

        upload_date = datetime.now(timezone.utc).isoformat()

    if args.directory:
        result = process_directory(
            args.directory,
            args.job_id,
            source=args.source,
            collection=args.collection,
            data_dir=data_dir,
            crops_dir=args.crops_dir,
            uploaded_by=args.uploaded_by,
            upload_date=upload_date,
        )
    else:
        result = process_uploaded_file(
            args.file,
            args.job_id,
            source=args.source,
            collection=args.collection,
            data_dir=data_dir,
            crops_dir=args.crops_dir,
            uploaded_by=args.uploaded_by,
            upload_date=upload_date,
        )

    if result["status"] == "error":
        sys.exit(1)

    # Session 105: Auto-assign photos and identities to community after ingest
    if args.community and result.get("status") in ("success", "partial"):
        try:
            from app.supabase_data import (
                add_photo_to_community,
                add_identity_to_community,
                get_supabase_client,
            )

            # Look up community ID from slug
            sb = get_supabase_client()
            community_id = None
            if sb:
                resp = sb.table("communities").select("id").eq("slug", args.community).execute()
                if resp.data:
                    community_id = resp.data[0]["id"]

            if community_id:
                photo_ids = result.get("photo_ids", [])
                for pid in photo_ids:
                    add_photo_to_community(pid, community_id)

                # Also tag identities created for these photos
                face_ids = result.get("face_ids", [])
                if face_ids:
                    from core.registry import IdentityRegistry

                    resolve_dir = data_dir or Path(os.environ.get("DATA_DIR", "data"))
                    registry = IdentityRegistry.load(resolve_dir / "identities.json")
                    for fid in face_ids:
                        identity = registry.get_identity_for_face(fid)
                        if identity:
                            add_identity_to_community(identity["identity_id"], community_id)

                print(f"[ingest] Tagged {len(photo_ids)} photos to community {args.community} ({community_id})")
            else:
                print(f"[ingest] WARNING: Community '{args.community}' not found in Supabase")
        except Exception as e:
            print(f"[ingest] Community tagging failed (non-fatal): {e}")

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
