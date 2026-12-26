#!/usr/bin/env python3
"""Rendered-page ink-density / gray-value uniformity proxy (PIL+numpy)."""
import argparse, json, os
import numpy as np
from PIL import Image

def analyze(path, header_crop=40):
    arr = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    h, w = arr.shape
    ink = 1.0 - arr / 255.0  # 0 white, 1 black
    # find text lines via horizontal ink projection (skip header area)
    row = (ink[header_crop:] > 0.25).sum(axis=1)
    lines=[]; inl=False; st=last=0
    for y, c in enumerate(row):
        yy = y + header_crop
        if c > 2:
            if not inl: st=yy; inl=True
            last=yy
        elif inl and yy-last>2:
            lines.append((st,last)); inl=False
    if inl: lines.append((st,last))
    if not lines:
        return {"file": path, "lines": 0}
    dens=[]; ys=[]
    for y0,y1 in lines:
        if y1-y0 < 6: continue
        band = ink[y0:y1+1,:]
        # restrict to columns with text (margin trimmed by 2% width)
        x0=int(w*0.02); x1=int(w*0.98)
        dens.append(float(band[:,x0:x1].mean()))
        ys.append((y0+y1)/2.0)
    dens=np.array(dens); idx=np.arange(len(dens))
    slope = float(np.polyfit(idx, dens, 1)[0]) if len(dens)>=2 else 0.0
    third = max(1, len(dens)//3)
    drift = float(dens[-third:].mean() - dens[:third].mean()) if len(dens)>=3 else 0.0
    win = max(1, min(4, len(dens)))
    wmeans=[float(dens[i:i+win].mean()) for i in range(max(0,len(dens)-win+1))]
    wr = (max(wmeans)-min(wmeans)) if wmeans else 0.0
    return {
        "file": path, "lines": len(dens),
        "ink_mean": round(float(dens.mean()),5),
        "ink_std": round(float(dens.std()),5),
        "ink_slope_per_line": round(slope,7),
        "first_last_third_ink_diff": round(drift,5),
        "window4_ink_range": round(wr,5),
        "ink_min": round(float(dens.min()),5),
        "ink_max": round(float(dens.max()),5),
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out")
    args=ap.parse_args()
    res=[analyze(p) for p in args.paths]
    agg={}
    for k in ["ink_mean","ink_std","ink_slope_per_line","first_last_third_ink_diff","window4_ink_range"]:
        vals=[abs(r[k]) if k in ("ink_slope_per_line","first_last_third_ink_diff","window4_ink_range") else r[k] for r in res if k in r]
        if vals: agg[k]={"mean":round(float(np.mean(vals)),6),"max_abs":round(float(np.max(np.abs(vals))),6)}
    out={"aggregate":agg,"pages":res}
    if args.out:
        with open(args.out,"w") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))

if __name__=="__main__":
    main()
