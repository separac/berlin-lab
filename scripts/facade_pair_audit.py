"""Measure reference-image feature overlap; does not establish a valid camera pose."""
import argparse
import itertools
import json
from pathlib import Path

import cv2
import numpy as np


def audit(folder: Path, ids: list[int]) -> dict:
    sift = cv2.SIFT_create(nfeatures=4000)
    features = {}
    matcher = cv2.BFMatcher()
    for page_id in ids:
        im = cv2.imread(str(folder / f"commons-{page_id}.jpg"), cv2.IMREAD_GRAYSCALE)
        if im is None:
            raise ValueError(f"Missing image: {page_id}")
        features[page_id] = sift.detectAndCompute(im, None)

    def good(x, y):
        if x is None or y is None or len(y) < 2:
            return {}
        return {m.queryIdx: m.trainIdx for pair in matcher.knnMatch(x, y, k=2)
                if len(pair) == 2 for m, n in [pair] if m.distance < .75 * n.distance}

    results = []
    for a, b in itertools.combinations(ids, 2):
        ka, da = features[a]
        kb, db = features[b]
        ab, ba = good(da, db), good(db, da)
        matches = [(i, j) for i, j in ab.items() if ba.get(j) == i]
        pts1 = np.array([ka[i].pt for i, _ in matches], dtype=np.float32)
        pts2 = np.array([kb[j].pt for _, j in matches], dtype=np.float32)
        rec = {"a": a, "b": b, "mutual_ratio_matches": len(matches),
               "fundamental_inliers": 0, "homography_inliers": 0}
        if len(matches) >= 8:
            cv2.setRNGSeed(7)
            _, mask = cv2.findFundamentalMat(pts1, pts2, cv2.FM_RANSAC, 2.0, .995)
            if mask is not None:
                rec["fundamental_inliers"] = int(np.sum(mask))
            cv2.setRNGSeed(7)
            _, mask = cv2.findHomography(pts1, pts2, cv2.RANSAC, 2.0)
            if mask is not None:
                rec["homography_inliers"] = int(np.sum(mask))
        results.append(rec)
    return {
        "method": "Mutual SIFT 0.75 + RANSAC 2px; preview images, unregistered.",
        "warning": "Repeated windows can cause false matches. Inliers are not evidence of valid reconstruction or scale.",
        "opencv": cv2.__version__,
        "pairs": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    result = audit(args.folder, args.ids)
    (args.folder / "pair-audit.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
