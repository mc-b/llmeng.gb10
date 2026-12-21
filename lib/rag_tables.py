"""Geometric table extraction from scans. OCR values are evidence, not verified facts."""
from bisect import bisect_right
from collections import defaultdict


def runs(indices, tolerance=3):
    groups = []
    for i in indices:
        i = int(i)
        if groups and i - groups[-1][-1] <= tolerance:
            groups[-1].append(i)
        else:
            groups.append([i])
    return [round(sum(group) / len(group)) for group in groups]


def grid_regions(image):
    """Find wide ruled tables, split where the column layout changes.

    Coordinates are pixels in the rendered page. This is a heuristic for
    orthogonal ruled tables, not a universal table recognition model.
    """
    import cv2
    import numpy as np
    rgb = np.asarray(image.convert('RGB'))
    h, w = rgb.shape[:2]
    # Dark and coloured rules (including faint cyan). Avoid grey header fills
    # by detecting local horizontal/vertical contrast rather than solid areas.
    gray = rgb.min(axis=2)
    local = cv2.GaussianBlur(gray, (0, 0), max(2, w / 500))
    mask = ((local.astype('int16') - gray.astype('int16') > 7) * 255).astype('uint8')
    # Include black rules even when the immediate neighbourhood is dark.
    mask[gray < 95] = 255
    horizontal = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, w // 5), 1)))
    vertical = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(12, h // 45))))
    dark = cv2.morphologyEx((gray < 220).astype('uint8') * 255, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(30,w//5),1)))
    # Thin long lines may be faint enough to escape local contrast detection.
    # Do not use a solid header band as a line.
    indices = np.flatnonzero((dark > 0).sum(axis=1) > w*.65)
    groups = np.split(indices, np.where(np.diff(indices)>max(2,h//500))[0]+1)
    faint = [int(g[len(g)//2]) for g in groups if 0<len(g)<h*.016]
    ys = runs(sorted(set(faint + list(np.flatnonzero((horizontal > 0).sum(axis=1) > w*.48)))), max(3,h//300))
    bands = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1-y0 < h*.008:
            continue
        xs = runs(np.flatnonzero((vertical[y0:y1+1] > 0).sum(axis=0) >= (y1-y0)*.70), max(3,w//300))
        if len(xs)<4 or xs[-1]-xs[0] < .45*w:
            continue
        bands.append((y0,y1,xs))
    # Merge adjacent bands whose primary column positions agree; headers
    # with spanning cells remain separate bands, not invented empty cells.
    tables=[]
    for y0,y1,xs in bands:
        if tables:
            prev=tables[-1]
            tol=max(5,w*.004)
            same=len(prev['xs'])==len(xs) and all(abs(a-b)<=tol for a,b in zip(prev['xs'],xs))
            if same and abs(prev['ys'][-1]-y0)<=h*.012:
                prev['ys'].append(y1)
                continue
        tables.append({'xs':xs,'ys':[y0,y1]})
    return tables, horizontal, vertical


def extract_grids(image, language='deu+eng', timeout=45):
    """One OCR pass per detected grid, with coordinates and confidence kept.

    Use min(R,G,B) to darken pale coloured date text. Remove only detected
    long rules, not generic character strokes. All rows remain unverified.
    """
    import cv2
    import numpy as np
    import pytesseract
    from PIL import Image
    tables, horizontal, vertical = grid_regions(image)
    rgb=np.asarray(image.convert('RGB'))
    h,w=rgb.shape[:2]
    gray=rgb.min(axis=2)
    results=[]
    for table in tables:
        xs,ys=table['xs'],table['ys']
        x0,x1,y0,y1=xs[0],xs[-1],ys[0],ys[-1]
        crop=gray[y0:y1+1,x0:x1+1].copy()
        rules=cv2.bitwise_or(horizontal[y0:y1+1,x0:x1+1],vertical[y0:y1+1,x0:x1+1])
        # Only remove pixels around the actual grid edges. Avoid removing
        # long strokes in the middle of a cell (e.g. dashes or underlining).
        edge=np.zeros_like(rules)
        pad=max(2,w//1000)
        for x in xs:
            cv2.line(edge,(x-x0,0),(x-x0,y1-y0),255,pad*2+1)
        for y in ys:
            cv2.line(edge,(0,y-y0),(x1-x0,y-y0),255,pad*2+1)
        crop[cv2.bitwise_and(rules,edge)>0]=255
        # Adaptive threshold deals with grey headers and light blue text.
        block=max(31,(w//45)|1)
        crop=cv2.adaptiveThreshold(crop,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,block,9)
        data=pytesseract.image_to_data(Image.fromarray(crop),lang=language,
            config='--psm 11',output_type=pytesseract.Output.DICT,timeout=timeout)
        cells=defaultdict(list); words=[]
        for i,word in enumerate(data['text']):
            word=word.strip()
            if not word: continue
            l,t,ww,hh=(int(data[k][i]) for k in ('left','top','width','height'))
            left,top=x0+l,y0+t
            c=bisect_right(xs,left+ww/2)-1; r=bisect_right(ys,top+hh/2)-1
            conf=float(data['conf'][i]); item=dict(text=word,confidence=conf,
                bbox=[left/w,top/h,(left+ww)/w,(top+hh)/h])
            if 0<=r<len(ys)-1 and 0<=c<len(xs)-1:
                cells[r,c].append((top,left,word,conf)); item.update(row=r,column=c)
            words.append(item)
        rows=[]; confidence=[]
        for r in range(len(ys)-1):
            row=[]; scores=[]
            for c in range(len(xs)-1):
                values=sorted(cells[r,c],key=lambda v:(v[0]//max(8,w//200),v[1]))
                row.append(' '.join(v[2] for v in values)); scores.append(min((v[3] for v in values),default=None))
            rows.append(row); confidence.append(scores)
        results.append(dict(method='opencv_tesseract',bbox=[x0/w,y0/h,x1/w,y1/h],
            rows=rows,confidence=confidence,words=words,x_lines=[x/w for x in xs],y_lines=[y/h for y in ys]))
    return results
