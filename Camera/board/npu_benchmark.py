#!/usr/bin/env python3
"""CPU vs NPU (Neutron) inference benchmark on the FRDM-i.MX95 (SCRUM-194, SCRUM-246, SCRUM-235).

Uses the board image's own onnxruntime 1.23.2 (providers: NeutronExecutionProvider, CPU).
For every model x provider: session creation time, how many graph nodes ONNX Runtime placed on
each provider (from its verbose log), latency over --runs runs after --warmup, and keypoint
agreement with the FP32 model on the CPU (the reference) on the fixture frames.

  python3 board/npu_benchmark.py --models models/yolov8n-pose.onnx models/yolov8n-pose-int8-head_fp32.onnx \
      --images fixtures --out results/npu-benchmark.json
"""
import argparse, glob, json, os, re, statistics, sys, tempfile, time
import numpy as np
import cv2
import onnxruntime as ort

INPUT = 640
LOWER = [11, 12, 13, 14, 15, 16]


def letterbox(bgr):
    h, w = bgr.shape[:2]
    s = min(INPUT / w, INPUT / h)
    nw, nh = int(w * s), int(h * s)
    px, py = (INPUT - nw) // 2, (INPUT - nh) // 2
    img = cv2.cvtColor(cv2.resize(bgr, (nw, nh)), cv2.COLOR_BGR2RGB)
    c = np.full((INPUT, INPUT, 3), 114, np.uint8)
    c[py:py + nh, px:px + nw] = img
    return np.ascontiguousarray((c.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]), s, px, py


def decode(out, s, px, py):
    o = out[0]
    i = int(np.argmax(o[4]))
    if o[4, i] < 0.3:
        return None
    k = o[5:, i].reshape(17, 3).copy()
    k[:, 0] = (k[:, 0] - px) / s
    k[:, 1] = (k[:, 1] - py) / s
    return float(o[4, i]), k


def make_session(model, provider, threads):
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.log_severity_level = 0  # verbose: node placement lines
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    providers = ["NeutronExecutionProvider", "CPUExecutionProvider"] if provider == "npu" else ["CPUExecutionProvider"]
    log = tempfile.TemporaryFile(mode="w+b")
    saved = os.dup(2)
    os.dup2(log.fileno(), 2)
    t0 = time.time()
    try:
        sess = ort.InferenceSession(model, so, providers=providers)
        err = None
    except Exception as e:  # report, keep going with the other combinations
        sess, err = None, str(e)
    finally:
        os.dup2(saved, 2)
        os.close(saved)
    create_ms = (time.time() - t0) * 1000
    log.seek(0)
    text = log.read().decode(errors="replace")
    placement = {}
    for m in re.finditer(r"Node\(s\) placed on \[(\w+)\]\. Number of nodes: (\d+)", text):
        placement[m.group(1)] = int(m.group(2))
    if not placement:
        m = re.search(r"All nodes placed on \[(\w+)\]\. Number of nodes: (\d+)", text)
        if m:
            placement[m.group(1)] = int(m.group(2))
    neutron_lines = [l for l in text.splitlines() if "eutron" in l][:20]
    return sess, err, create_ms, placement, neutron_lines


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--images", default="fixtures")
    p.add_argument("--runs", type=int, default=50)
    p.add_argument("--warmup", type=int, default=5)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--providers", default="cpu,npu")
    p.add_argument("--out")
    a = p.parse_args()
    files = sorted(glob.glob(os.path.join(a.images, "**", "*.png"), recursive=True))
    frames = [cv2.imread(f) for f in files]
    inputs = [letterbox(f) for f in frames]
    ref_model = a.models[0]
    ref, _, _, _, _ = make_session(ref_model, "cpu", a.threads)
    ref_out = [decode(ref.run(None, {"images": x})[0], s, px, py) for x, s, px, py in inputs]
    results = {"board_onnxruntime": ort.__version__, "available_providers": ort.get_available_providers(),
               "reference": ref_model + " on CPU", "frames": [os.path.relpath(f, a.images) for f in files],
               "runs": a.runs, "threads": a.threads, "results": []}
    for model in a.models:
        for prov in a.providers.split(","):
            sess, err, create_ms, placement, nlines = make_session(model, prov, a.threads)
            r = {"model": model, "model_bytes": os.path.getsize(model), "provider": prov,
                 "session_create_ms": round(create_ms, 1), "node_placement": placement,
                 "neutron_log": nlines, "error": err}
            if sess is not None:
                x0 = inputs[0][0]
                for _ in range(a.warmup):
                    sess.run(None, {"images": x0})
                lat = []
                for i in range(a.runs):
                    x = inputs[i % len(inputs)][0]
                    t = time.perf_counter()
                    sess.run(None, {"images": x})
                    lat.append((time.perf_counter() - t) * 1000)
                lat.sort()
                errs, agree = [], 0
                for (x, s, px, py), rr in zip(inputs, ref_out):
                    q = decode(sess.run(None, {"images": x})[0], s, px, py)
                    agree += int((rr is None) == (q is None))
                    if rr is not None and q is not None:
                        errs += [float(np.hypot(*(rr[1][j, :2] - q[1][j, :2]))) for j in LOWER if rr[1][j, 2] >= 0.5]
                r.update(latency_ms_mean=round(statistics.fmean(lat), 2), latency_ms_p50=round(lat[len(lat) // 2], 2),
                         latency_ms_p95=round(lat[int(0.95 * (len(lat) - 1))], 2),
                         fps_inference_only=round(1000 / statistics.fmean(lat), 1),
                         person_agreement=agree / len(inputs),
                         lower_kp_err_px_mean=round(statistics.fmean(errs), 2) if errs else None,
                         lower_kp_err_px_max=round(max(errs), 2) if errs else None)
            results["results"].append(r)
            print(json.dumps({k: v for k, v in r.items() if k != "neutron_log"}), flush=True)
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        json.dump(results, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
