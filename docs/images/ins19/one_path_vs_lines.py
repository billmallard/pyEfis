#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""The same 255 canvas-crossing segments painted as one path and as 255 lines,
at seven orientations and two widths (INS19 evidence; see README.md).

    QT_QPA_PLATFORM=offscreen python3 docs/images/ins19/one_path_vs_lines.py 480
"""
import sys,time,math,statistics
from PyQt6.QtGui import QImage,QPainter,QPen,QColor,QPainterPath
from PyQt6.QtCore import Qt,QPointF
from PyQt6.QtWidgets import QApplication
app=QApplication(sys.argv[:1])
S=int(sys.argv[1]) if len(sys.argv)>1 else 480
img=QImage(S,S,QImage.Format.Format_ARGB32_Premultiplied)
def zig(n):
    return [((i%2)*1.0,((i*7)%100)/100) for i in range(n)]
def run(pts,w,th,sep=False,join=Qt.PenJoinStyle.SvgMiterJoin):
    c,s=math.cos(math.radians(th)),math.sin(math.radians(th))
    P=[(S/2+(x-0.5)*S*c-(y-0.5)*S*s, S/2+(x-0.5)*S*s+(y-0.5)*S*c) for x,y in pts]
    paths=[]
    if sep:
        for a,b in zip(P,P[1:]):
            p=QPainterPath(QPointF(*a)); p.lineTo(QPointF(*b)); paths.append(p)
    else:
        p=QPainterPath(QPointF(*P[0]))
        for q in P[1:]: p.lineTo(QPointF(*q))
        paths=[p]
    dy=sum(abs(b[1]-a[1]) for a,b in zip(P,P[1:]))/S; dx=sum(abs(b[0]-a[0]) for a,b in zip(P,P[1:]))/S
    ts=[]
    for _ in range(3):
        img.fill(0); q=QPainter(img); q.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen=QPen(QColor("#c0c0c0"),w*S/100); pen.setJoinStyle(join); pen.setMiterLimit(4); q.setPen(pen)
        t=time.perf_counter()
        for p in paths: q.drawPath(p)
        q.end(); ts.append((time.perf_counter()-t)*1000)
    return statistics.median(ts),dx,dy
for w in (1,10):
  for sep in (False,True):
    for th in (0,15,30,45,60,75,90):
        t,dx,dy=run(zig(256),w,th,sep)
        print(f"w{w} sep={sep!s:5} th={th:3} t={t:7.1f}ms  sumdx={dx:6.1f} sumdy={dy:6.1f} euclid={sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(zig(256),zig(256)[1:])):6.1f}",flush=True)
