"""
figuras.py

Gráficas de la memoria (figuras/*.png), hechas con los CSV de code/resultados. Se ejecuta desde esta carpeta:
    python figuras.py
El diagrama de flujo (figuras/flujo.png) sale de flujo.dot con Graphviz (dot -Tpng -Gdpi=300 flujo.dot -o figuras/flujo.png)
y figuras/dashboard.png es un montaje de tres capturas del dashboard.
"""
import os
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family":["TeX Gyre Termes","Times New Roman","DejaVu Serif"],"font.size":8,"axes.titlesize":8,"axes.labelsize":8,"xtick.labelsize":7,"ytick.labelsize":7,
  "legend.fontsize":7,"axes.spines.top":False,"axes.spines.right":False,"axes.linewidth":0.6,"xtick.major.width":0.6,"ytick.major.width":0.6,
  "savefig.dpi":300,"axes.grid":True,"grid.linewidth":0.3,"grid.color":"#d0d0d0","legend.frameon":False,"mathtext.fontset":"stix"})
AQUI=os.path.dirname(os.path.abspath(__file__))
R=os.path.join(AQUI,"..","..","code","resultados")+os.sep
def lee(p,f): return pd.read_csv(R+p+"/"+f,sep=";",decimal=",",keep_default_na=False,na_values=[""])
AZ="#1f5fae"; NA="#e07b00"; VE="#2e8b57"; RO="#c0392b"; AM="#d4a017"; GR="#7f8c8d"; LI="#8e44ad"
O=os.path.join(AQUI,"figuras")+os.sep; W1=3.45; W2=7.1
def fh(s): 
    h,m,x=s.split(":"); return int(h)*3600+int(m)*60+float(x)

# F2 distancias TWR y TMA
s=lee("full_day","separations.csv")
fig,ax=plt.subplots(figsize=(W1,1.9))
b=np.arange(2,10.6,0.25)
ax.hist(s.TWR_DIST_NM.dropna(),bins=b,color=AZ,alpha=.85,label="TWR zone (first detection of the follower)")
ax.hist(s.TMA_MIN_DIST_NM.dropna(),bins=b,histtype="step",color="k",lw=.8,label="TMA zone (closest point of the pair)")
ax.axvline(3,color=RO,lw=1,ls="--"); ax.text(2.92,ax.get_ylim()[1]*.55,"3 NM",color=RO,fontsize=7,ha="right")
ax.set_xlabel("Distance between consecutive departures (NM)"); ax.set_ylabel("Pairs"); yt=ax.get_ylim()[1]; ax.set_ylim(0,yt*1.45); ax.legend(loc="upper right")
fig.tight_layout(pad=.3); fig.savefig(O+"distancias.png"); plt.close()

# F3 pareja más cercana
ss=lee("full_day","separation_samples.csv"); p=ss[(ss.LEADER_CALLSIGN=="TVF42PY")&(ss.FOLLOWER_CALLSIGN=="VLG6504")].copy()
p["t"]=p.TIME.map(fh)/60
fig,ax=plt.subplots(figsize=(W1,1.75))
for z,c,mk in [("TWR",RO,"o"),("TMA",AZ,".")]:
    q=p[p.ZONE==z]; ax.plot(q.t,q.DIST_NM,mk+"-" if z=="TMA" else mk,color=c,ms=4 if z=="TWR" else 3,lw=.8,label=("TWR detection" if z=="TWR" else "TMA samples"))
ax.axhline(3,color=RO,ls="--",lw=.8); ax.axhline(3,color=RO,ls="--",lw=.8)
ax.text(p.t.min()-0.4,3.03,"3 NM (radar and LoA minimum)",ha="left",va="bottom",fontsize=7,color=RO)
ax.set_ylabel("Distance (NM)"); ax.set_xlabel("Time (UTC)")
tk=np.arange(np.floor(p.t.min()*2)/2,p.t.max()+.5,.5)
ax.set_xticks(tk); ax.set_xticklabels([f"{int(x//60):02d}:{int(x%60):02d}:{int(round((x%1)*60)):02d}" for x in tk])
ax.set_xlim(p.t.min()-0.45,p.t.max()+.05); ax.legend(loc="upper left",bbox_to_anchor=(0,.95)); fig.tight_layout(pad=.3); fig.savefig(O+"pareja.png"); plt.close()

# F4 viraje: mapa + histograma
tr=lee("full_day","departure_trajectories.csv"); tu=lee("full_day","turn_24L.csv")
fig,(a1,a2)=plt.subplots(1,2,figsize=(W2,2.4),gridspec_kw={"width_ratios":[1.25,1]})
g=tr[tr.RUNWAY=="LEBL-24L"]
for cs,q in list(g.groupby("CALLSIGN"))[:497]:
    a1.plot(q.X_NM,q.Y_NM,color="#c8c8c8",lw=.25,zorder=1)
col={"Early":LI,"In window":VE,"Late":RO}
for w in ["Late","In window","Early"]:
    q=tu[tu.TURN_WINDOW==w]; a1.scatter(q.TURN_X_NM,q.TURN_Y_NM,s=4,color=col[w],label=w+f" ({len(q)})",zorder=3,lw=0)
# DVOR y punto de costa en plano: usar turn lat/lon -> aproximar con regresión lineal lat/lon->x,y
import numpy.linalg as la
A=np.c_[tu.TURN_LAT,tu.TURN_LON,np.ones(len(tu))].astype(float); ok=~np.isnan(A).any(1)
cx=la.lstsq(A[ok],tu.TURN_X_NM.values[ok].astype(float),rcond=None)[0]; cy=la.lstsq(A[ok],tu.TURN_Y_NM.values[ok].astype(float),rcond=None)[0]
def xy(lat,lon): return (np.array([lat,lon,1])@cx, np.array([lat,lon,1])@cy)
dv=xy(41+18/60+25.6/3600,2+6/60+28.1/3600); co=xy(41+16/60+5.4/3600,2+2/60)
a1.plot([dv[0],co[0]+(co[0]-dv[0])*.6],[dv[1],co[1]+(co[1]-dv[1])*.6],color=AM,lw=1,ls="--",zorder=2)
a1.text(15.2,9.15,"R-234",color=AM,fontsize=7,ha="center",va="bottom",rotation=33)
a1.plot(*dv,"k^",ms=4); a1.text(dv[0]+.05,dv[1]+.05,"DVOR BCN",fontsize=7)
d24=xy(41+16/60+56.32/3600,2+4/60+27.66/3600); t24=xy(41+17/60+31.99/3600,2+6/60+11.81/3600)
a1.plot([d24[0],t24[0]],[d24[1],t24[1]],"k-",lw=2.2,solid_capstyle="butt"); a1.text(t24[0]+.05,t24[1]-.15,"RWY 24L",fontsize=7)
a1.set_xlim(d24[0]-2.8,t24[0]+.9); a1.set_ylim(d24[1]-2.6,dv[1]+.5); a1.set_aspect("equal")
a1.set_xlabel("x (NM, stereographic plane)"); a1.set_ylabel("y (NM)"); a1.legend(loc="lower right",markerscale=2.5,title="Start of the turn",title_fontsize=7)
a1.set_title("(a) Position of the start of the turn",loc="left")
al=tu.TURN_ALT_FT.dropna(); bb=np.arange(0,1350,25)
for w in ["Early","In window","Late"]:
    pass
a2.hist(al,bins=bb,color=AZ,alpha=.85)
for v,tx,c in [(402,"402 ft",LI),(500,"500 ft",VE)]:
    a2.axvline(v,color=c,ls="--",lw=.9); 
yt=a2.get_ylim()[1]; a2.set_ylim(0,yt*1.22)
a2.text(402,yt*1.17,"402 ft ",color=LI,ha="right",va="top",fontsize=7); a2.text(500,yt*1.17," 500 ft",color=VE,ha="left",va="top",fontsize=7)
a2.axvline(al.median(),color="k",lw=.8); a2.text(al.median()+15,yt*1.04,f"median {al.median():.0f} ft",fontsize=7,va="top")
a2.set_xlabel("QNH altitude at the start of the turn (ft)"); a2.set_ylabel("RWY 24L departures"); a2.set_xlim(0,1300)
a2.set_title("(b) Altitude at the start of the turn",loc="left")
fig.tight_layout(pad=.3,w_pad=1.2); fig.savefig(O+"viraje.png"); plt.close()

# F5 detección de un viraje
cs="VLG3YR"; q=tr[tr.CALLSIGN==cs].copy(); q["t"]=q.TIME_S-q.TIME_S.min()
r=tu[tu.CALLSIGN==cs].iloc[0]; tt=fh(r.TURN_TIME)-q.TIME_S.min(); trs=fh(r.RA_SAMPLE_TIME)-q.TIME_S.min()
q=q[q.t<=tt+70]
fig,ax=plt.subplots(3,1,figsize=(W1,2.7),sharex=True)
b5=q[q.RA_DEG.notna()]
ax[0].plot(b5.t,b5.RA_DEG,"o-",color=AZ,ms=3,lw=.8); ax[0].axhspan(-3,3,color="#eeeeee",zorder=0); ax[0].set_ylabel("RA (°)")
tta0=b5.TTA_DEG.iloc[0]; ax[1].plot(b5.t,b5.TTA_DEG-tta0,"o-",color=AZ,ms=3,lw=.8); ax[1].axhspan(-3,3,color="#eeeeee",zorder=0); ax[1].set_ylabel("ΔTTA (°)")
h=q[q.HDG_DEG.notna()]; ax[2].plot(h.t,h.HDG_DEG,".-",color="k",ms=3,lw=.8); ax[2].set_ylabel("HDG (°)")
for a in ax: a.axvline(tt,color=VE,lw=1); 
ax[0].axvline(trs,color=AZ,lw=.8,ls=":")
ax[0].text(trs,ax[0].get_ylim()[0],"  RA sample that\n  confirms the turn",fontsize=6.5,va="bottom",color=AZ)
ax[2].text(tt+38,h.HDG_DEG.max()-4,f"start of the turn: {r.TURN_ALT_FT:.0f} ft\n(heading changed 2° to the left)",fontsize=6.5,va="top",color=VE)
ax[2].set_xlabel(f"Time since the first detection of {cs} (s)")
fig.tight_layout(pad=.3,h_pad=.2); fig.savefig(O+"deteccion.png"); plt.close()

# F6 NADP
n=lee("full_day","nadp_24L.csv"); d=n.IAS_DIFF_KT.dropna()
fig,ax=plt.subplots(figsize=(W1,1.8)); bb=np.arange(-30,121,5)
ax.hist(d[d<15],bins=bb,color=LI,label=f"NADP 1 ({(d<15).sum()})"); ax.hist(d[d>=15],bins=bb,color=AM,label=f"NADP 2 ({(d>=15).sum()})")
ax.axvline(15,color="k",ls="--",lw=.8); ax.text(14,ax.get_ylim()[1]*.92,"15 kt threshold",fontsize=7,ha="right")
ax.set_xlabel("IAS(3000 ft) − IAS(800 ft) (kt)"); ax.set_ylabel("RWY 24L departures"); ax.legend(loc="upper right")
fig.tight_layout(pad=.3); fig.savefig(O+"nadp.png"); plt.close()

# F7 umbral
th=lee("full_day","thr_altitude_speed.csv"); ins=th[th.PASSES_THR.astype(str)=="True"]
fig,(a1,a2)=plt.subplots(1,2,figsize=(W1,1.75))
for rw,c in [("LEBL-24L",AZ),("LEBL-06R",NA)]:
    q=ins[ins.RUNWAY==rw]; lab=rw.replace("LEBL-","RWY ")
    a1.hist(q.THR_ALT_FT,bins=np.arange(0,1300,80),color=c,alpha=.75,label=lab,density=True)
    a2.hist(q.THR_IAS_KT.dropna(),bins=np.arange(120,200,4),color=c,alpha=.75,label=lab,density=True)
a1.set_xlabel("Altitude over the DER (ft)"); a2.set_xlabel("IAS over the DER (kt)"); a1.set_ylabel("Share of departures")
a1.set_yticks([]); a2.set_yticks([]); a1.legend(loc="upper right")
fig.tight_layout(pad=.3); fig.savefig(O+"umbral.png"); plt.close()

# F decoding funnel? hourly departures + LoA
s["h"]=s.FOLLOWER_ATOT.str[:2].astype(int)
fig,ax=plt.subplots(figsize=(W1,1.6))
dp=th.copy(); dp["h"]=dp.ATOT.str[:2].astype(int)
c24=dp[dp.RUNWAY=="LEBL-24L"].groupby("h").size().reindex(range(24),fill_value=0); c06=dp[dp.RUNWAY=="LEBL-06R"].groupby("h").size().reindex(range(24),fill_value=0)
ax.bar(range(24),c24,color=AZ,label="RWY 24L",width=.8); ax.bar(range(24),c06,bottom=c24,color=NA,label="RWY 06R",width=.8)
li=s[s.INC_LOA.astype(str)=="True"].groupby("h").size().reindex(range(24),fill_value=0)
ax2=ax.twinx(); ax2.plot(range(24),li,"o-",color=RO,ms=2.5,lw=.8,label="LoA infringements"); ax2.set_ylabel("LoA infringements",color=RO); ax2.spines["right"].set_visible(True); ax2.grid(False); ax2.tick_params(colors=RO)
ax.set_xticks(range(0,24,3)); ax.set_xticklabels([f"{h:02d}:00" for h in range(0,24,3)]); ax.set_ylabel("Departures per hour")
h1,l1=ax.get_legend_handles_labels(); h2,l2=ax2.get_legend_handles_labels(); ax.legend(h1+h2,l1+l2,loc="lower left",bbox_to_anchor=(0,1.0),ncol=3)
ax.set_ylim(0,max(c24+c06)*1.1)
fig.tight_layout(pad=.3); fig.savefig(O+"horas.png"); plt.close()
print("ok")
