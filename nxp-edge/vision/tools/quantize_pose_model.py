#!/usr/bin/env python3
"""INT8 quantisation and accuracy check for yolov8n-pose (SCRUM-193, SCRUM-235).

Makes static QDQ INT8 models from the FP32 ONNX model, calibrated on real camera frames, and
measures how far the INT8 keypoints move from the FP32 ones on frames NOT used for calibration.

  quantize_pose_model.py quantize --calib DIR_OR_VIDEO [--calib ...] [--max-calib 100]
                                  [--out-dir models] [--variants full,head_fp32]
  quantize_pose_model.py evaluate --images DIR_OR_VIDEO [--max 200] --models a.onnx b.onnx
                                  [--report results/x.json]

Preprocessing is the same letterbox as src/pose_detector.cpp (640x640, RGB, /255, pad 114),
so calibration sees exactly what the app feeds the model.

Variants
  full       every Conv/Mul/... in INT8 (smallest, all of it can go to the NPU)
  wholehead_fp32  backbone + neck INT8, the whole detection head (/model.22) FP32
  head_fp32  backbone + neck + head convolutions INT8; the box/keypoint decode after the
             head convolutions (/model.22 Reshape/Concat/DFL/Sigmoid/arith) stays FP32,
             because pixel coordinates do not survive an 8-bit range well.
"""
import argparse, glob, hashlib, json, os, random, sys, time
import numpy as np
import cv2
import onnx
import onnxruntime as ort
from onnxruntime.quantization import (CalibrationDataReader, QuantFormat, QuantType,
                                      CalibrationMethod, quantize_static)
from onnxruntime.quantization.shape_inference import quant_pre_process

INPUT = 640
LOWER = [11, 12, 13, 14, 15, 16]  # hips, knees, ankles (COCO)


def letterbox(bgr):
    h, w = bgr.shape[:2]
    s = min(INPUT / w, INPUT / h)
    nw, nh = int(w * s), int(h * s)
    px, py = (INPUT - nw) // 2, (INPUT - nh) // 2
    img = cv2.cvtColor(cv2.resize(bgr, (nw, nh)), cv2.COLOR_BGR2RGB)
    canvas = np.full((INPUT, INPUT, 3), 114, np.uint8)
    canvas[py:py + nh, px:px + nw] = img
    x = canvas.astype(np.float32) / 255.0
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None]), s, px, py


def list_frames(sources, limit, seed=0, skip=()):
    """Image files under directories, or frames of videos. Deterministic sample."""
    items = []
    for src in sources:
        if os.path.isdir(src):
            for ext in ("png", "jpg", "jpeg"):
                items += [("img", p, 0) for p in glob.glob(os.path.join(src, "**", "*." + ext),
                                                           recursive=True)]
        elif os.path.isfile(src):
            cap = cv2.VideoCapture(src)
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); cap.release()
            items += [("vid", src, i) for i in range(n)]
    items = sorted(set(items))
    items = [it for it in items if it[1] + "#" + str(it[2]) not in skip]
    random.Random(seed).shuffle(items)
    return items[:limit] if limit else items


def load(item):
    kind, path, idx = item
    if kind == "img":
        return cv2.imread(path)
    cap = cv2.VideoCapture(path); cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read(); cap.release()
    return frame if ok else None


class Reader(CalibrationDataReader):
    def __init__(self, items):
        self.it = iter(items)
    def get_next(self):
        for item in self.it:
            f = load(item)
            if f is not None:
                return {"images": letterbox(f)[0]}
        return None


def head_decode_nodes(model_path, whole_head=False):
    m = onnx.load(model_path)
    keep = []
    for n in m.graph.node:
        if not n.name.startswith("/model.22/"):
            continue
        if whole_head or not any(k in n.name for k in ("/cv2.", "/cv3.", "/cv4.")):
            keep.append(n.name)
    return keep


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cmd_quantize(a):
    items = list_frames(a.calib, a.max_calib, seed=1)
    if len(items) < 10:
        sys.exit("need at least 10 calibration frames, found %d" % len(items))
    os.makedirs(a.out_dir, exist_ok=True)
    pre = os.path.join(a.out_dir, "_pre.onnx")
    # Per-channel INT8 weights need DequantizeLinear(axis), i.e. opset >= 13; the exported
    # model is opset 12, so convert it first (no numeric change).
    src = onnx.load(a.model)
    opset = max(o.version for o in src.opset_import if o.domain in ("", "ai.onnx"))
    if opset < 13:
        from onnx import version_converter
        src = version_converter.convert_version(src, 13)
    up = os.path.join(a.out_dir, "_opset13.onnx")
    onnx.save(src, up)
    quant_pre_process(up, pre, skip_symbolic_shape=True)
    os.remove(up)
    meta = {"source_model": a.model, "source_sha256": sha256(a.model),
            "calibration_frames": len(items), "calibration_sources": a.calib,
            "calibration_list": [it[1] + "#" + str(it[2]) for it in items],
            "calibration_method": a.calib_method, "variants": {}}
    for variant in a.variants.split(","):
        out = os.path.join(a.out_dir, "yolov8n-pose-int8-%s%s.onnx" % (
            variant, "" if a.calib_method == "minmax" else "-" + a.calib_method))
        exclude = (head_decode_nodes(pre) if variant == "head_fp32" else
                   head_decode_nodes(pre, whole_head=True) if variant == "wholehead_fp32" else [])
        t0 = time.time()
        quantize_static(pre, out, Reader(items), quant_format=QuantFormat.QDQ,
                        activation_type=QuantType.QInt8, weight_type=QuantType.QInt8,
                        per_channel=True,
                        calibrate_method={"minmax": CalibrationMethod.MinMax,
                                          "percentile": CalibrationMethod.Percentile,
                                          "entropy": CalibrationMethod.Entropy}[a.calib_method],
                        nodes_to_exclude=exclude,
                        extra_options={"ActivationSymmetric": False, "WeightSymmetric": True})
        meta["variants"][variant] = {"path": out, "bytes": os.path.getsize(out),
                                     "sha256": sha256(out), "fp32_nodes": len(exclude),
                                     "seconds": round(time.time() - t0, 1)}
        print("wrote", out, os.path.getsize(out), "bytes")
    os.remove(pre)
    with open(os.path.join(a.out_dir, "int8_quantization%s.json" % (
            "" if a.calib_method == "minmax" else "-" + a.calib_method)), "w") as f:
        json.dump(meta, f, indent=1)


def decode(out, s, px, py, conf_min=0.3):
    o = out[0]  # [56, 8400]
    conf = o[4]
    i = int(np.argmax(conf))
    if conf[i] < conf_min:
        return None
    k = o[5:, i].reshape(17, 3).copy()
    k[:, 0] = (k[:, 0] - px) / s
    k[:, 1] = (k[:, 1] - py) / s
    return float(conf[i]), k


def cmd_evaluate(a):
    skip = set()
    if a.exclude_list:
        skip = set(json.load(open(a.exclude_list))["calibration_list"])
    items = list_frames(a.images, a.max, seed=2, skip=skip)
    sessions = {m: ort.InferenceSession(m, providers=["CPUExecutionProvider"]) for m in a.models}
    ref = a.models[0]
    stats = {m: {"frames": 0, "person_agree": 0, "kp_err_px": [], "conf_diff": [], "ms": []}
             for m in a.models[1:]}
    ref_ms = []
    for item in items:
        f = load(item)
        if f is None:
            continue
        x, s, px, py = letterbox(f)
        t = time.time(); r = decode(sessions[ref].run(None, {"images": x})[0], s, px, py)
        ref_ms.append((time.time() - t) * 1000)
        for m in a.models[1:]:
            t = time.time(); q = decode(sessions[m].run(None, {"images": x})[0], s, px, py)
            st = stats[m]; st["ms"].append((time.time() - t) * 1000); st["frames"] += 1
            st["person_agree"] += int((r is None) == (q is None))
            if r is not None and q is not None:
                st["conf_diff"].append(abs(r[0] - q[0]))
                for j in LOWER:
                    if r[1][j, 2] >= 0.5:
                        st["kp_err_px"].append(float(np.hypot(*(r[1][j, :2] - q[1][j, :2]))))
    report = {"reference": ref, "frames": len(items), "reference_ms_mean_host": float(np.mean(ref_ms)),
              "note": "frames not used for calibration; errors are INT8 vs FP32 on the same frame, "
                      "lower-body keypoints the FP32 model saw at >=0.5 confidence; timing is the "
                      "host CPU, not the board", "models": {}}
    for m, st in stats.items():
        e = np.array(st["kp_err_px"]) if st["kp_err_px"] else np.zeros(1)
        report["models"][m] = {
            "bytes": os.path.getsize(m), "frames": st["frames"],
            "person_detection_agreement": st["person_agree"] / max(1, st["frames"]),
            "lower_kp_err_px_mean": float(e.mean()), "lower_kp_err_px_p95": float(np.percentile(e, 95)),
            "lower_kp_err_px_max": float(e.max()),
            "person_conf_abs_diff_mean": float(np.mean(st["conf_diff"])) if st["conf_diff"] else None,
            "ms_mean_host": float(np.mean(st["ms"]))}
    print(json.dumps(report, indent=1))
    if a.report:
        os.makedirs(os.path.dirname(a.report) or ".", exist_ok=True)
        json.dump(report, open(a.report, "w"), indent=1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("quantize")
    q.add_argument("--model", default="models/yolov8n-pose.onnx")
    q.add_argument("--calib", action="append", required=True)
    q.add_argument("--max-calib", type=int, default=100)
    q.add_argument("--out-dir", default="models")
    q.add_argument("--variants", default="head_fp32")
    q.add_argument("--calib-method", choices=["minmax", "percentile", "entropy"], default="minmax")
    e = sub.add_parser("evaluate")
    e.add_argument("--images", action="append", required=True)
    e.add_argument("--max", type=int, default=200)
    e.add_argument("--models", nargs="+", required=True)
    e.add_argument("--exclude-list", help="int8_quantization.json: skip its calibration frames")
    e.add_argument("--report")
    a = p.parse_args()
    {"quantize": cmd_quantize, "evaluate": cmd_evaluate}[a.cmd](a)


if __name__ == "__main__":
    main()
